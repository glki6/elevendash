"""What the dashboard calls a ball or a shot: every rule that turns a measured number into a name, in one place.

The log measures the ball (speed, rotation, where and when it touched what); it never says what stroke was played. So
every name here is a rule on those measurements, and each rule is one of three kinds, said where it is set:
  physics   something the ball does in the game, the same for every player (how the table bounce changes spin)
  geometry  a line on the table (its end, thirds of its width or length)
  band      steps of a measured number, always shown with their numbers (speed in m/s, time in seconds)
None is fitted to where one player's results change. The rules are the same for your shots and your opponent's, and
against the AI and online: they read only what both kinds of log carry.

11hero's own rules (extract.shot_type: Push/Chop/Drive/SlowLoop/FastLoop; metrics.SPIN_T: +/-20 r/s) stay as they
are for the 11hero metrics only, so that table keeps matching 11hero.com (research/CALIBRATION.md). Nothing else uses
them.

The build hands every number below to the page (DEFS, in the definitions dataset), so the page never keeps its own
copy. Saved goals carry VERSION: a goal made under other names says so instead of being counted again under these.
"""
import math

VERSION = 2

BALL_R = 0.02                       # m, the ball's radius
TABLE_L, TABLE_W = 1.37, 0.7625     # half the table's length (net to end) and half its width, m

# ---------------- spin ----------------
# The rotation the log gives is split three ways against the ball's path, as 11hero splits it (CALIBRATION.md):
#   top   about the level axis across the path: + topspin, - backspin (11hero's top/bottom part)
#   side  about the axis square to that one and to the path: + curves the ball to the hitter's left
#   screw about the path itself (corkscrew): it does not bend the flight
# Spin does not change in flight, so the spin off the bat is the spin the ball lands with.


def spin_parts(vel, rr):
    """(top, side, screw) in r/s from a velocity and the log's rotation rate (degrees a second), or None."""
    if not vel or not rr or not any(vel):
        return None
    w = [r / 360 for r in rr]
    h = math.hypot(vel[0], vel[2])
    n = math.sqrt(sum(v * v for v in vel))
    if h < 1e-6:
        return None
    t = (vel[2] / h, 0.0, -vel[0] / h)
    s = tuple(v / n for v in vel)
    d = (t[1] * s[2] - t[2] * s[1], t[2] * s[0] - t[0] * s[2], t[0] * s[1] - t[1] * s[0])
    dot = lambda a, b: a[0] * b[0] + a[1] * b[1] + a[2] * b[2]
    return dot(w, t), dot(w, d), dot(w, s)


# How strong top or back spin is: the speed of the ball's surface from that spin over the ball's level speed, off the
# bat. Physics: at the bounce the game pulls every ball toward rolling, its bottom not slipping on the table. Below
# rolling the bounce adds topspin and the ball checks; above it the ball kicks on and loses some spin; the change is
# nil at rolling exactly. A rally ball keeps about 0.7 of its level speed by the time it lands, so it lands rolling
# when this ratio off the bat is about 0.7. Backspin weaker than about 0.2 is turned to topspin by the bounce; stronger
# backspin keeps spinning backward after it. (Measured on the game's physics, 2026-12; see research/DEFINITIONS.md.)
HEAVY_BACK, ROLLING = -0.2, 0.7
KINDS = ('B', 'b', 't', 'T')        # heavy backspin, light backspin, topspin, heavy topspin
KIND_NAME = {'B': 'heavy backspin', 'b': 'light backspin', 't': 'topspin', 'T': 'heavy topspin'}


def ratio(vel, top):
    h = math.hypot(vel[0], vel[2])
    return 2 * math.pi * BALL_R * top / h if h > 1e-6 else None


def spin_kind(r):
    """B heavy backspin (still backspin after a bounce), b light backspin (a bounce turns it to topspin), t topspin
    (below rolling where it lands), T heavy topspin (rolling or more: it kicks on), None not measured."""
    if r is None:
        return None
    return 'B' if r < HEAVY_BACK else 'b' if r < 0 else 't' if r < ROLLING else 'T'


# Sidespin, physics of the game's flight: it bends the ball sideways, and over a level distance D the bend is
# BEND_K * s * D**2, where s is the sidespin's ratio off the bat (ratio() of the side part, as for top and back spin).
# That is what Magnus lift gives (a sideways push in proportion to spin times speed, for a time of distance over speed),
# so the bend over a distance does not depend on the speed. Fitted on the game's flights (2026-12): 0.069-0.075 at
# every distance from 0.5 to 3.5 m, slow or fast, serve or rally ball. The bounce leaves sidespin as it is.
# Named by how far it bends the ball over the length of the table (geometry; about how far a rally ball flies from a
# bat behind one end to its bounce on the far half), so by about the bounce: no sidespin when less than the ball's own width
# (40 mm), light sidespin up to half a bat's width (75 mm; a blade is about 150 mm wide), heavy beyond. The bend grows
# with the square of the distance, so by the receiver's bat it is more again.
# Its own measure, apart from the kind above, so one ball can be heavy topspin and heavy sidespin. Corkscrew (screw)
# does not bend the flight and is not named. The AI puts no sidespin on the ball: against it no ball has any.
BEND_K = 0.0726                     # bend in m per m of flight squared, per unit of the ratio
BALL_D, HALF_BAT = 0.040, 0.075     # m
TABLE_LONG = 2 * TABLE_L            # the whole length of the table, m
SIDE_LIGHT = BALL_D / (BEND_K * TABLE_LONG ** 2)        # the ratio that bends the ball a ball's width: about 0.073
SIDE_HEAVY = HALF_BAT / (BEND_K * TABLE_LONG ** 2)      # half a bat's width: about 0.138


def bend(vel, side):
    """How far the ball's sidespin bends it over the length of the table, in m, + toward its hitter's left; None
    when there is no measure."""
    s = ratio(vel, side) if vel and side is not None else None
    return None if s is None else BEND_K * s * TABLE_LONG ** 2


def curve(b):
    """The sidespin of a bend in m (bend()): +2 heavy, +1 light, curving to its hitter's left; -1 light, -2 heavy, to
    the hitter's right; 0 no sidespin; None not measured."""
    if b is None:
        return None
    a = abs(b)
    n = 2 if a >= HALF_BAT else 1 if a >= BALL_D else 0
    return n if b > 0 else -n


# ---------------- strokes ----------------
# What the ball's spin off the bat says the stroke was. Backspin: a push when met over the table (geometry: within its
# end), a chop from behind it. Topspin: a loop when heavy (physics: it lands rolling or more), a drive otherwise. Speed
# is its own measure, so loops are not split by speed.
STROKES = ('Drive', 'Loop', 'Push', 'Chop')


def stroke(kind, contact_z):
    if kind is None:
        return None
    if kind in 'Bb':
        return 'Push' if abs(contact_z) < TABLE_L else 'Chop'
    return 'Loop' if kind == 'T' else 'Drive'


# ---------------- where it bounced ----------------
# Geometry: thirds of the table. Across: the middle third of the width (25.4 cm either side of the centre line).
# Along a half: the third nearest the net is Short, then Middle, then Long. "Short" is not the coaching sense of a ball
# that would bounce twice: in the game almost no ball does.
WIDTH_THIRD = 2 * TABLE_W / 6
LENGTH_THIRD = TABLE_L / 3


def side_of(x):
    """x in the viewer's view (+ their right)."""
    return 'left' if x < -WIDTH_THIRD else 'right' if x > WIDTH_THIRD else 'middle'


def depth_of(z):
    d = abs(z)
    return 'short' if d < LENGTH_THIRD else 'middle' if d < 2 * LENGTH_THIRD else 'long'


DEPTH_LETTER = {'short': 's', 'middle': 'h', 'long': 'l'}

# ---------------- speed and time: bands ----------------
SPEED_EDGES = (6, 8, 10, 12, 14)    # m/s, every speed band on the page and in the brief
FAST, HARD = 10, 12                 # a fast ball (the pace filter), a hard hit of yours
TIME_EDGES = (0.10, 0.14, 0.18, 0.25)   # s, from the bounce on your half to your bat
# Rising or falling as you met it is physics: the sign of the ball's upward speed as it reached your bat.


def band(v, edges):
    """Index of the band v falls in: 0 below the first edge, len(edges) at or above the last; None for None."""
    if v is None:
        return None
    return next((i for i, e in enumerate(edges) if v < e), len(edges))


# ---------------- one hit ----------------


def measured(e):
    """Whether the log has the ball's state after this hit (a contact of extract's track), not only as it arrived."""
    vel, rr = e.get('vel'), e.get('rr')
    return bool(vel and rr and any(vel)) and not (e.get('pre') is not None and vel == e.get('pre') and rr == e.get('prr'))


def describe(h, e):
    """Add the names to one hit (extract's hit dict h, its track contact e, which may be None): kind, stroke, bend (m
    over the table's length) and curve (its sidespin, see curve()), sd (sidespin, r/s), screw (r/s), measured. A hit the log has no state after (the reader fell back to the ball as it
    arrived) is not measured and gets no names. A serve keeps the stroke Serve."""
    vel, rr = (e or {}).get('vel'), (e or {}).get('rr')
    parts = spin_parts(vel, rr) if e and measured(e) else None
    r = ratio(vel, parts[0]) if parts else None
    h['measured'] = r is not None
    h['kind'] = spin_kind(r) if h['measured'] else None
    h['sd'] = parts[1] if h['measured'] else None
    h['screw'] = parts[2] if h['measured'] else None
    h['bend'] = bend(vel, parts[1]) if h['measured'] else None
    h['curve'] = curve(h['bend'])
    h['stroke'] = 'Serve' if h.get('serve') else stroke(h['kind'], h['pos'][2])
    return h


def describe_point(p):
    """describe() every hit of a point, each with its own contact in the point's track (in order)."""
    tr = [e for e in p.get('track') or [] if e.get('k') == 'hit']
    same = len(tr) == len(p['hits'])
    for i, h in enumerate(p['hits']):
        describe(h, tr[i] if same else None)


DEFS = {
    'version': VERSION, 'heavyBack': HEAVY_BACK, 'rolling': ROLLING, 'bendK': BEND_K, 'ballD': BALL_D,
    'halfBat': HALF_BAT, 'sideLight': round(SIDE_LIGHT, 4), 'sideHeavy': round(SIDE_HEAVY, 4),
    'widthThird': round(WIDTH_THIRD, 4), 'lengthThird': round(LENGTH_THIRD, 4), 'tableL': TABLE_L, 'tableW': TABLE_W,
    'speedEdges': list(SPEED_EDGES), 'fast': FAST, 'hard': HARD, 'timeEdges': list(TIME_EDGES),
}
