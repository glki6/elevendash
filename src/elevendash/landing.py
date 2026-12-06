"""The landing call: how a shot ended, as the point replay's line call gives it.

The replay works the same call out in the page (verdict() in the point replay's script of index.template.html), from
the same rounded numbers its track carries (builddata.contact_fields), and Shot analysis shows this one for every
miss of yours. tests/test_misscall.py holds the two together: change one and change the other.

Your view: the hitter of a shot of yours stands at z below 0. Metres and seconds unless said.
"""
GAP = 4000          # 1/1000 s: a contact this long after the one before is not part of the point (the ball rolling away)
TABLE_W, TABLE_L = 0.7625, 1.37                 # half the table's width and length
TABLE_Y, BALL_R, GRAVITY = 0.76, 0.02, 9.81     # the height of the table's top and the ball's radius; m/s²


def _contact(f):
    """One contact of contact_fields as the replay reads it: metres, seconds, velocities in m/s ([x, y up, z])."""
    v3 = lambda i: [f[i] * 0.1, f[i + 1] * 0.1, f[i + 2] * 0.1] if len(f) > i + 2 and f[i] != '' else None
    e = {'k': f[0], 'x': f[1] / 100, 'z': f[2] / 100, 'y': f[3] / 100, 't': f[4] / 1000}
    if f[0] == 'h':
        e.update(you=f[5] == 'y', shot=f[8], pre=v3(10), post=v3(13))
    else:
        e['pre'] = v3(5)
    return e


def _flight(a, b):
    """The ball's flight from contact a to contact b as the replay draws it: [x, y, z] at a share u of the time gone.
    With the velocity off the bat and the one it arrived with, the cubic that leaves and arrives with them; with one,
    a steady pull that fits it; with neither, gravity alone."""
    T, p0, p1 = b['t'] - a['t'], [a['x'], a['y'], a['z']], [b['x'], b['y'], b['z']]
    v0, v1 = a['post'] if a['k'] == 'h' else None, b['pre']
    up = lambda p: [p[0], BALL_R, p[2]] if p[1] < BALL_R else p
    if not T > 0:
        return lambda u: p1
    if v0 and v1:
        def at(u):
            u2 = u * u
            u3 = u2 * u
            h00, h10, h01, h11 = 2 * u3 - 3 * u2 + 1, (u3 - 2 * u2 + u) * T, 3 * u2 - 2 * u3, (u3 - u2) * T
            return up([h00 * p0[i] + h10 * v0[i] + h01 * p1[i] + h11 * v1[i] for i in range(3)])
        return at
    if v1:
        return lambda u: up([p1[i] - v1[i] * (1 - u) * T + (p0[i] - p1[i] + v1[i] * T) * (1 - u) * (1 - u) for i in range(3)])
    if v0:
        return lambda u: up([p0[i] + v0[i] * u * T + (p1[i] - p0[i] - v0[i] * T) * u * u for i in range(3)])
    return lambda u: [p0[0] + (p1[0] - p0[0]) * u, p0[1] + (p1[1] - p0[1]) * u + 0.5 * GRAVITY * T * T * u * (1 - u),
                      p0[2] + (p1[2] - p0[2]) * u]


def call(fields, i):
    """How the shot at fields[i] (contact_fields' fields, one per contact) ended. n into the net: it touched the net
    and came down on the hitter's side. h on the hitter's own half of the table. s short of the net: it came down off
    the table on the hitter's side without touching the net (it dropped short, went off the side of that half, went
    backwards, or under the table). l long and w wide: it crossed the net and missed the table, by where its flight
    comes down to the table's height; out at a corner, by the bigger gap. o a serve whose first bounce was on the far
    half. '' it landed. u the log stops before it comes down. A serve's first bounce, on its own half, is not where it
    came down; a contact more than GAP after the one before is not part of the point."""
    ev, prev = [], None
    for f in fields:
        if prev is not None and f[4] - prev > GAP:
            break
        prev = f[4]
        ev.append(_contact(f))
    if i >= len(ev):
        return 'u'
    h = ev[i]
    after = []
    for e in ev[i + 1:]:
        if e['k'] == 'h':
            break
        if e['t'] > h['t']:
            after.append(e)
    own = lambda e: (e['z'] > 0) != h['you']
    skip = next((j for j, e in enumerate(after) if e['k'] in ('b', 'o')), None) if h['shot'] == 'S' else None
    if skip is not None and not (after[skip]['k'] == 'b' and own(after[skip])):
        skip = None
    land = next((e for j, e in enumerate(after) if j != skip and e['k'] in ('b', 'o')), None)
    if land is None:
        return 'u'
    i1 = next(j for j in range(i + 1, len(ev)) if ev[j] is land)
    clip = any(e['k'] == 'n' for e in ev[i + 1:i1])
    far = 1 if h['you'] else -1
    if land['k'] == 'b':
        if own(land):
            return 'n' if clip else 'h'
        if h['shot'] == 'S' and not any(e['k'] == 'b' for e in ev[i + 1:i1]):
            return 'o'
        return ''
    if land['z'] * far <= 0:
        return 'n' if clip else 's'
    pts = []
    for j in range(i, i1):
        fl = _flight(ev[j], ev[j + 1])
        pts += [fl(s / 40) for s in range(41)]
    k = next((j for j in range(1, len(pts)) if pts[j - 1][2] * far < 0 and pts[j][2] * far >= 0), 0)
    off = lambda q: (max(0, abs(q[0]) - TABLE_W), max(0, q[2] * far - TABLE_L))
    d = next((q for q in pts[k:] if q[1] <= TABLE_Y + BALL_R), None) or [land['x'], land['y'], land['z']]
    dx, dz = off(d)
    if not dx and not dz:
        dx, dz = off([land['x'], land['y'], land['z']])
    if not dx and not dz:
        return 's'          # it came down past the net inside the table's outline: under the table
    return 'l' if dz >= dx else 'w'
