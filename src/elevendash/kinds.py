"""Kinds of ball, for "Where your misses pile up": your returns and rally shots grouped by the ball that came at you,
and the weakness finder: the kinds you miss or do not reach more often than other balls that came just as fast, ranked by
what that costs you a match. Its rows are the one list every later view of a weakness reads.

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
stroke letter), inSpeed (the incoming ball's speed in 0.1 m/s, missing or '-' where unknown) and cls (spin kind, side,
depth, pace and sidespin letters of the ball that came, '-' where unknown). The builder's records also say whether the
player won the point (pw), which is how the plan counts what landing a kind of ball is worth.
"""
import math
import re
from collections import Counter, defaultdict, namedtuple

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


# The finder's rules, each with its reason.
LEAST = 30       # fewest comparable balls for a kind to be rated: fewer say nothing about the player
BAND_MIN = 10    # fewest other balls in a speed band for it to stand for that speed; a thinner band is left out on both sides
# Pace makes a ball hard for anyone (less time to answer it), so the yardstick holds it equal: the other balls of the same
# role at the same speed, in 1 m/s bands of the incoming speed. Side, spin and depth are what a player trains, so they
# are what the finder is there to flag.
BAND = 10        # 1 m/s, in the 0.1 m/s units of inSpeed
# About 40 kinds are tested at once, so some will pass a lone z of 2 by chance: a clear weakness needs z of 2.5 and a gap
# big enough to be worth training.
GAP_MIN = 0.05
Z_MIN = 2.5
# Combos (builddata's plan_combos): two balls of the AI's in a row whose points you win clearly less often than the other
# points that got as far, ranked from COMBO_MIN points (as the page's Tactics, Patterns) at COMBO_Z (the page's rule for
# many comparisons, one in a hundred), at most MAX_COMBOS of them.
COMBO_MIN, COMBO_Z, MAX_COMBOS = 30, 2.58, 5
HOWS = {'net': 'n', 'own': 'h', 'short': 's', 'long': 'l', 'wide': 'w', 'unreached': 'x'}      # the miss codes of a record

# One kind of ball and how the player does against it. kind is kind()'s tuple; key is its slug (letters, digits, hyphens);
# n balls were compared, failed of them failed, rate = failed / n; yardstick is the player's failure rate on the other
# kinds of the same role at the same speeds; extra is the balls a match that fail beyond it; z is the gap in standard
# errors of the gap (see finder); clear marks a gap of GAP_MIN and z of Z_MIN; miss counts the failed balls by how (HOWS keys);
# balls and balls_failed count every ball of the kind, including those with no usable speed or in a left-out band.
Weakness = namedtuple('Weakness', 'key kind n failed rate yardstick extra z clear miss balls balls_failed')


def key(k):
    """A kind's stable slug: its non-empty parts joined by hyphens, e.g. 'A-CP-b' for rally shots against light backspin."""
    return '-'.join(p for p in k if p)


# The shapes of a key (key()) and the kind each makes: the role says which parts a key holds. Letters are builddata's cls:
# spin B b t T, side B F M, depth s h l, pace f s, sidespin n bB fF. A chop or a push has backspin off the bat by what the
# names call it (names.stroke), so its spin is B or b.
SHAPES = (
    (re.compile(r'R-([BbtT])-([BFM])-([shl])-(n|bB|fF)'), lambda m: ('R', '', m[1], m[2], m[3], '', m[4])),
    (re.compile(r'A-([BbtT])-([BFM])-([fs])-(n|bB|fF)'), lambda m: ('A', '', m[1], m[2], '', m[3], m[4])),
    (re.compile(r'A-' + BACKSPIN_STROKES + r'-([Bb])'), lambda m: ('A', BACKSPIN_STROKES, m[1], '', '', '', '')),
)


def parse(slug):
    """The kind tuple a key stands for (key's inverse), so that a measure of one kind's balls can be built from its key
    alone, long after the kind has left the plan. A return is 'R-spin-side-depth-curve', a rally shot against a chop or a
    push 'A-CP-spin', any other rally shot 'A-spin-side-pace-curve'. ValueError for anything else."""
    for shape, make in SHAPES:
        m = shape.fullmatch(str(slug))
        if m:
            return make(m)
    raise ValueError(f'{slug!r} is not the key of a kind of ball')


def speed_band(r):
    """The 1 m/s band of the ball that came at the record, or None where the speed is unknown."""
    v = r.get('inSpeed')
    if isinstance(v, str):
        v = int(v) if re.fullmatch(r'\d+', v) else None
    return None if v is None or v < 0 else v // BAND


class Tally:
    """What the finder counts in some records, kept apart from the records so that tallies add up: the training plan
    tallies each session once, and any run of sessions is then one sum (update). by_kind and by_role hold n, failed and
    miss_<how> for each speed band; seen counts every ball of a kind, with or without a speed: n, failed, won (the balls
    that landed in a point the player won, from the record's pw), again (the landed balls whose next ball in the point
    was of the same kind, from the record's again: a chop after a chop) and won_on (of the landed balls not followed by
    one of the same kind, those in a point the player won)."""
    __slots__ = ('by_kind', 'by_role', 'seen')

    def __init__(self, records=()):
        self.by_kind, self.by_role = defaultdict(lambda: defaultdict(Counter)), defaultdict(lambda: defaultdict(Counter))
        self.seen = defaultdict(Counter)
        for r in records:
            self.add(r)

    def add(self, r):
        k = kind(r)
        if k is None:
            return
        s = self.seen[k]
        s['n'] += 1
        s['failed'] += not r['ok']
        s['won'] += bool(r['ok'] and r.get('pw'))
        s['again'] += bool(r['ok'] and r.get('again'))
        s['won_on'] += bool(r['ok'] and not r.get('again') and r.get('pw'))
        b = speed_band(r)
        if b is None:
            return
        for t in (self.by_kind[k][b], self.by_role[k[0]][b]):
            t['n'] += 1
            t['failed'] += not r['ok']
            t['miss_' + r['miss']] += 1

    def update(self, other):
        for mine, theirs in ((self.by_kind, other.by_kind), (self.by_role, other.by_role)):
            for k, bands in theirs.items():
                for b, c in bands.items():
                    mine[k][b].update(c)
        for k, c in other.seen.items():
            self.seen[k].update(c)
        return self


def finder(records, matches):
    """Weakness rows, one per kind with LEAST comparable balls (those with a speed, in a band where the other balls of the
    role number BAND_MIN or more), most costly first (extra, then key); `matches` is how many matches the records span.
    records may be a Tally.

    z is the gap over its spread when the kind is no worse than the others (the test of two shares, band by band): in each
    band both shares are counted from balls, the kind's and the others', so both vary by chance, around the band's
    shared rate p; the band's gap spreads by p(1-p)(1/kind's balls + 1/others), weighted by the kind's share of its balls
    in the band. A yardstick taken as exact made a small comparison look certain (2 of 30 failed against 0 of 10 read as
    a weakness). The spread is 0 only when, in each kept band, every ball failed or every one landed: then there is no
    gap."""
    tally = records if isinstance(records, Tally) else Tally(records)
    by_kind, by_role, seen = tally.by_kind, tally.by_role, tally.seen
    rows = []
    for k, bands in by_kind.items():
        kept = []           # (the kind's counts in the band, how many other balls, how many of them failed)
        for b, mine in bands.items():
            rest = by_role[k[0]][b]['n'] - mine['n']
            if rest >= BAND_MIN:
                kept.append((mine, rest, by_role[k[0]][b]['failed'] - mine['failed']))
        n = sum(m['n'] for m, _, _ in kept)
        if n < LEAST:
            continue
        failed = sum(m['failed'] for m, _, _ in kept)
        # the others' share first, as the yardstick has always been summed: a gap of exactly GAP_MIN rounds the same way
        rate, yard = failed / n, sum(m['n'] * (f / rest) for m, rest, f in kept) / n
        var = 0.0
        for m, rest, f in kept:
            p = (m['failed'] + f) / (m['n'] + rest)
            var += (m['n'] / n) ** 2 * p * (1 - p) * (1 / m['n'] + 1 / rest)
        z = (rate - yard) / math.sqrt(var) if var > 0 else 0.0
        miss = {h: sum(m['miss_' + c] for m, _, _ in kept) for h, c in HOWS.items()}
        rows.append(Weakness(key(k), k, n, failed, rate, yard, (rate - yard) * n / max(matches, 1), z,
                             rate - yard >= GAP_MIN and z >= Z_MIN, miss, seen[k]['n'], seen[k]['failed']))
    return sorted(rows, key=lambda w: (-w.extra, w.key))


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
