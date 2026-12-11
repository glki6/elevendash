"""Kinds of ball, for "Where your misses pile up": your returns and rally shots grouped by the ball that came at you,
and the kinds you miss or do not reach more often than usual, ranked by what that costs you a match.

Every name is names.py's. A return is grouped by the serve: its spin kind, the side it came to and its depth. A rally
shot against a chop or a push (any ball that left the opponent's bat with backspin) is grouped by its spin kind alone,
heavy or light backspin, whatever its side or speed: backspin balls are few, and split further they would make pieces
too small to stand out. Every other rally ball (a drive or a loop) is grouped by its spin kind, the side it came to and
whether it was fast.

Returns and those rally balls are also split by the ball's sidespin (names.curve), by the way it curves alone: none,
toward your backhand side, toward your forehand side. Light and heavy sidespin go together, so that a kind of ball is not
cut into pieces too small to stand out; the explorer's filter names the same three (n, bB, fF). Against the AI nearly
every ball has none, so its kinds stay as they were.

A record is one row of the shot explorer (builddata.shot_records): role S, R or A, ok, miss, inShot (the opponent's
stroke letter) and cls (spin kind, side, depth, pace and sidespin letters of the ball that came, '-' where unknown).
"""
import math
from collections import Counter, defaultdict

BACKSPIN_STROKES = 'CP'      # chop, push: the opponent's strokes with backspin, as one kind of ball (field 'came')


CURVES = {'n': 'n', 'b': 'bB', 'B': 'bB', 'f': 'fF', 'F': 'fF'}      # sidespin letter (cls[4]): the way it curves


def kind(r):
    """The kind of ball a record faced, as (role, came, spin, side, depth, pace, curve), or None for one left out (a
    serve, a ball the log has no spin for, or one whose side, or for a return whose depth, is unknown). curve is the
    explorer's sidespin filter: n none, bB toward your backhand side, fF toward your forehand side; '' for chops and
    pushes, which are not split by it."""
    c = r.get('cls')
    if r['role'] == 'S' or not c or c[0] == '-' or c[1] == '-' or (r['role'] == 'R' and c[2] == '-'):
        return None
    if r.get('inShot') and r['inShot'] in BACKSPIN_STROKES and r['role'] == 'A':
        return ('A', BACKSPIN_STROKES, c[0], '', '', '', '')
    curve = CURVES.get(c[4:5])
    if curve is None:
        return None
    if r['role'] == 'R':
        return ('R', '', c[0], c[1], c[2], '', curve)
    return ('A', '', c[0], c[1], '', c[3], curve)


def costly(records, matches, least=30):
    """The kinds missed more often than the usual rate for the same role, with at least `least` balls, most costly
    first: (extra, key, tally, usual), where extra is the balls a match that fail beyond the usual rate and tally
    counts n, failed and miss_<how> for each way a ball failed."""
    base, groups = defaultdict(Counter), defaultdict(Counter)
    for r in records:
        key = kind(r)
        if key is None:
            continue
        for t in (base[key[0]], groups[key]):
            t['n'] += 1
            t['failed'] += not r['ok']
            t['miss_' + r['miss']] += 1
    found = []
    for key, t in groups.items():
        usual = base[key[0]]['failed'] / base[key[0]]['n']
        if t['n'] >= least and t['failed'] / t['n'] > usual:
            found.append((round((t['failed'] / t['n'] - usual) * t['n'] / matches, 3), key, t, usual))
    found.sort(key=lambda g: (-g[0], g[1]))
    return found


def at_same_speeds(these, others, least_band, least, gap_min, z_min):
    """Two sets of shots compared at the same speeds, each a list of (speed band, landed, went wide). The others' rate
    is taken in each band and weighted by how many of these fell in it, so a difference in speed between the two sets
    does not count as a difference in landing; a band with fewer than least_band of the others is left out on both
    sides. None when either side has fewer than `least` shots left. Else a dict: n (these counted), landed and wide
    (percent of these), other_landed and other_wide (the others' at these speeds), and clear: -1 these land less often,
    1 more often, 0 no clear difference (a gap under gap_min points, or one that large turns up by chance more often
    than z_min allows: the spread of these' rate and of the weighted rate together)."""
    H, O = defaultdict(Counter), defaultdict(Counter)
    for rows, into in ((these, H), (others, O)):
        for b, ok, wide in rows:
            c = into[b]
            c['n'] += 1
            c['ok'] += bool(ok)
            c['wide'] += bool(wide)
    bands = [b for b in H if O[b]['n'] >= least_band]
    hn, on = sum(H[b]['n'] for b in bands), sum(O[b]['n'] for b in bands)
    if hn < least or on < least:
        return None
    same = lambda f: sum(H[b]['n'] * O[b][f] / O[b]['n'] for b in bands) / hn
    hl, hw, ol, ow = sum(H[b]['ok'] for b in bands) / hn, sum(H[b]['wide'] for b in bands) / hn, same('ok'), same('wide')
    var = hl * (1 - hl) / hn + sum((H[b]['n'] / hn) ** 2 * (O[b]['ok'] / O[b]['n']) * (1 - O[b]['ok'] / O[b]['n']) / O[b]['n']
                                   for b in bands)
    gap = 100 * (hl - ol)
    clear = abs(gap) >= gap_min and var > 0 and abs(hl - ol) / math.sqrt(var) >= z_min
    return {'n': hn, 'landed': 100 * hl, 'wide': 100 * hw, 'other_landed': 100 * ol, 'other_wide': 100 * ow,
            'clear': (1 if gap > 0 else -1) if clear else 0}
