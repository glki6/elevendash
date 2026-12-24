"""Extract matches -> games -> points -> hits/bounces from an Eleven Table Tennis VR log (ALL-*.log).

Calibrated against 11hero.com (see CALIBRATION.md): hit speed/spin/top-back component and shot types match exactly.
Usage: python -m elevendash.extract <log> [<log> ...] > matches.json   (or import extract_log)
"""
import io, json, math, re, sys

# [MM/DD/YYYY HH:MM:SS][ms,frame]: wall clock to the second, then milliseconds since the app started
TS = re.compile(r'^\[(\d+)/(\d+)/(\d+) (\d+:\d+:\d+)\](?:\[(\d+),)?')
VEC = re.compile(r'\(([^)]*)\)')
POST = re.compile(r'postCollisionState:\{pos:\(([^)]*)\),vel:\(([^)]*)\),rRate:\(([^)]*)\)')
# Online, the opponent's game sends each of their tosses and hits: where the ball was and its state just after
# (the same post-hit velocity and rotation rate a local hit logs). These are the only record of the opponent's shots.
REMOTE = re.compile(r'\[MPMatch\]Received ball (hit|toss) from opponent: pos:\(([^)]*)\) vel:\(([^)]*)\) rrate:\(([^)]*)\)')
ATTACK = ('Drive', 'SlowLoop', 'FastLoop')
# The AI's level, two ways: "Difficulty:100" as it is set (gone since game version 0.477), and "Difficulty level:100"
# each time the AI plays a ball. Both are in every older log, and agree in all of its matches.
LEVEL = re.compile(r'Difficulty( level)?:\s*(\d+)')
# The game's version, on the log's first line.
VERSION = re.compile(r'application version -- (\d[\w.]*)')
# The setting to have the game's old AI back (patches.py), which version 0.475 brought. The game prints its AI settings as
# it starts and saves them before nearly every match. ("True" has not been seen in a log yet: that it means the old AI is
# by its name and the game's notes.)
LEGACY = '"useLegacyAI":"'
# Online, the game's server messages carry both players' ratings. Only numbers are read from them, never a name; the
# player ids are used to tell which rating is yours and are not kept.
SELF = re.compile(r'"user":\{"Id":"(\d+)"')
SNAPSHOT = re.compile(r'"PlayerIds":\[([^\]]*)\],"PlayerELOs":\[([^\]]*)\]')
STAKES = ('HomeUserId', 'AwayUserId', 'winnerELODiffIfHomeWins', 'winnerELODiffIfAwayWins', 'loserELODiffIfHomeWins',
          'loserELODiffifAwayWins')


def _field(text, key):
    m = re.search('"' + key + r'":"?(-?\d+)', text)
    return m and m[1]


def rating(self_id, snap, stakes):
    """Your rating and your opponent's as an online match starts, and what the match is worth to you: {you, opp,
    ranked, win, lose} (win and lose: the change to your rating either way, None when the log does not say)."""
    if not snap or self_id not in snap['ids'] or len(snap['ids']) != 2:
        return None
    i = snap['ids'].index(self_id)
    out = {'you': snap['elos'][i], 'opp': snap['elos'][1 - i], 'ranked': snap['ranked'], 'win': None, 'lose': None}
    if stakes and {stakes['HomeUserId'], stakes['AwayUserId']} == set(snap['ids']):
        home = stakes['HomeUserId'] == self_id
        out['win'] = int(stakes['winnerELODiffIfHomeWins' if home else 'winnerELODiffIfAwayWins'])
        out['lose'] = int(stakes['loserELODiffifAwayWins' if home else 'loserELODiffIfHomeWins'])
    return out


def v3(s):
    return tuple(float(x) for x in s.split(','))


def top_back(vel, rrate):
    """Top(+)/back(-) spin component in rev/s: spin projected on the horizontal axis perpendicular to travel."""
    vx, _, vz = vel
    n = math.hypot(vx, vz) or 1e-9
    wx, _, wz = (r / 360 for r in rrate)
    return wx * (vz / n) + wz * (-vx / n)


# How the ball flies in the game: gravity, drag, and the lift of its spin, which grows ever less as the spin does.
# Fitted on the AI's serves of logs that hold their state both off the bat and at the first bounce (research/DEFINITIONS.md).
GRAVITY, DRAG, LIFT, LIFT_FADE, BALL_R = 9.81, 0.1262, 0.0041, 1.151, 0.02
STEP = 0.004                    # s


def flown_from(pos, vel, rrate, z):
    """The velocity a ball had at z, given where it is now, its velocity and its rotation rate: its flight run
    backwards. None when it did not come from there, or turned on its way."""
    w = [math.radians(r) for r in rrate]
    surface = BALL_R * math.hypot(*w)

    def pull(v):
        s = math.hypot(*v)
        lift = LIFT / (1 + LIFT_FADE * surface / s)
        return (lift * (w[1] * v[2] - w[2] * v[1]) - DRAG * s * v[0],
                lift * (w[2] * v[0] - w[0] * v[2]) - DRAG * s * v[1] - GRAVITY,
                lift * (w[0] * v[1] - w[1] * v[0]) - DRAG * s * v[2])

    at = pos[2]
    for _ in range(250):                    # 1 s: a serve bounces within 0.3 s
        if abs(at - z) < 0.001:             # m; the last step can pass it by a tenth of that
            return tuple(vel)
        if (at - z) * vel[2] <= 0:          # flying toward z
            return None
        dt = min(STEP, (at - z) / vel[2])
        half = [v - a * dt / 2 for v, a in zip(vel, pull(vel))]
        at -= half[2] * dt
        vel = [v - a * dt for v, a in zip(vel, pull(half))]
    return None


def serve_off_bat(ev):
    """Give a serve whose state off the bat is not logged the one its first bounce tells. Since game version 0.477 the
    log has none for the AI's serves. Spin does not change in flight, so it is exact; the velocity is flown back."""
    i = next((i for i, e in enumerate(ev) if e['k'] == 'hit'), None)
    if i is None or not ev[i].get('bare') or i + 1 == len(ev):
        return
    hit, land = ev[i], ev[i + 1]
    if land['k'] != 'table' or land['side'] != hit['side'] or not (hit['pos'] and land['pos'] and land['pre'] and land['prr']):
        return
    vel, rr = flown_from(land['pos'], land['pre'], land['prr'], hit['pos'][2]), land['prr']
    if vel:
        hit.update(speed=math.hypot(*vel), spin=math.hypot(*rr) / 360, top=top_back(vel, rr), vel=vel, rr=rr)


def shot_type(h):
    if h['top'] < 0:
        return 'Push' if abs(h['pos'][2]) < 1.35 else 'Chop'
    if h['spin'] >= 50:
        return 'FastLoop' if h['speed'] >= 10.5 else 'SlowLoop'
    return 'Drive'


def finish_point(pt):
    """Derive serve/success/winning/open-up flags for one finished point (11hero definitions)."""
    ev = pt.pop('_ev')
    serve_off_bat(ev)
    hits = []
    for i, e in enumerate(ev):
        if e['k'] != 'hit':
            continue
        h = {k: e[k] for k in ('side', 'pos', 'speed', 'spin', 'top', 'gt')}
        h['n'] = len(hits) + 1
        h['serve'] = h['n'] == 1
        # bounces after this hit, up to the next hit
        nb = []
        for f in ev[i + 1:]:
            if f['k'] == 'hit':
                break
            if f['k'] == 'table':
                nb.append(f['side'])
        opp = 'B' if h['side'] == 'A' else 'A'
        if h['serve']:
            h['ok'] = len(nb) >= 2 and nb[0] == h['side'] and nb[1] == opp
        else:
            h['ok'] = bool(nb) and nb[0] == opp
        h['shot'] = 'Serve' if h['serve'] else shot_type(h)
        hits.append(h)
    for a, b in zip(hits, hits[1:]):
        b['open'] = (not b['serve']) and b['shot'] in ATTACK and a['top'] < 0
    for h in hits:
        h.setdefault('open', False)
        h['win'] = False
    mine = [h for h in hits if h['side'] == pt['winner']]
    if mine and mine[-1]['ok']:
        mine[-1]['win'] = True          # the winner's last (successful) shot won the point
    pt['hits'] = hits
    pt['bounces'] = [{'side': e['side'], 'pos': e['pos'], 'by': e['by']} for e in ev if e['k'] == 'table']
    toss = next((e for e in ev if e['k'] == 'toss'), None)
    pt['toss'] = toss and {'side': toss['side'], 'pos': toss['pos'], 'speed': toss['speed']}
    pt['server'] = hits[0]['side'] if hits else (toss['side'] if toss else None)
    # every ball contact in order, for the point replay: toss, hits, table, net, and anything else it touched
    # (vel, rr: the ball's velocity and rotation rate just after a hit; pre, prr: as it arrived at any contact)
    pt['track'] = [{k: e[k] for k in ('k', 'side', 'pos', 'gt', 'by', 'vel', 'rr', 'pre', 'prr') if e.get(k) is not None}
                   for e in ev if e.get('pos')]
    pts = [e['pos'] for e in ev if e.get('pos')]
    pt['dist'] = sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))
    # when the point ran, in seconds since the app started: the clock a session recording is lined up against
    ats = [e['at'] for e in ev if e.get('at') is not None]
    pt['t0'], pt['t1'] = (min(ats), max(ats)) if ats else (None, None)
    return pt


def extract_log(path, text=None):
    """The matches in a log file; text: the log's text when it is not read from path (the trainer's live copy)."""
    matches, m, game, pt = [], None, None, None
    user_side, ai, diff, strict = 'A', False, None, None
    patch = None             # the game's version
    legacy = None            # whether the game's setting for its old AI is on; None: a version with no such setting
    hand = None              # 'right' or 'left': the player's paddle hand, from the paddle settings the game loads
    pending_post = None      # post-hit state from the latest Dynamic Collision block
    block = None             # MyCollision block being read
    score = {'A': 0, 'B': 0}
    date = None
    ms = None                # milliseconds since app start, from the latest line that carried them
    self_id = None           # your player id, from the sign-in reply: tells which of two ratings is yours
    snap = stakes = None     # the ratings and the rating stakes of the online match about to start

    def close_block():
        nonlocal block, pending_post
        b, block = block, None
        if not b or pt is None or 'type' not in b:
            return
        typ = b['type']
        side = typ[-1] if typ[-1] in 'AB' else None
        # pre, prr: the ball's velocity and rotation rate as it arrived at this contact
        e = {'gt': b.get('gameTime'), 'pos': b.get('position'), 'pre': b.get('velocity'), 'prr': b.get('rotationRate')}
        # gameTime is the app clock in seconds, except on a toss, where it is 0: then the line's own clock stands in
        e['at'] = e['gt'] if e['gt'] else (b['ms'] / 1000 if b.get('ms') is not None else None)
        if typ.startswith('Toss'):
            e.update(k='toss', side=side, speed=math.hypot(*b.get('velocity', (0, 0, 0))))
        elif typ.startswith('Hit'):
            vel = rr = None
            if isinstance(pending_post, tuple) and b.get('position') and math.dist(pending_post[0], b['position']) < 1e-4:
                vel, rr = pending_post[1], pending_post[2]
            if vel is None:          # no matching post-hit state: fall back to the pre-hit values
                vel, rr, e['bare'] = b.get('velocity', (0, 0, 0)), b.get('rotationRate', (0, 0, 0)), True
            e.update(k='hit', side=side, speed=math.hypot(*vel), spin=math.hypot(*rr) / 360, top=top_back(vel, rr), vel=vel, rr=rr)
            pending_post = None
        elif typ.startswith('Table'):
            e.update(k='table', side=side, by=b.get('relativeSender', '')[-1:])
        elif typ == 'Net':
            e.update(k='net')
        else:
            e.update(k='other')
        pt['_ev'].append(e)

    def remote(kind, pos, vel, rr):
        """The opponent's toss or hit in an online match, from the message their game sent."""
        if not any(vel):         # between points the game sends a ball at rest out of play, at (0,-10,0)
            return
        ev = pt['_ev']
        if any(x.get('remote') and x['pos'] == pos for x in ev[-4:]):
            return               # the same message logged twice
        if kind == 'hit' and not any(x['k'] == 'toss' for x in ev):
            return               # before the toss the ball is out of play: a serve sent after the point was given,
                                 # or the opponent playing with the ball between points
        at = ms / 1000 if ms is not None else None
        # the time it arrived: the bounces that follow are timed by the local game from then on
        e = {'gt': at, 'at': at, 'pos': pos, 'side': 'B' if user_side == 'A' else 'A', 'remote': True}
        if kind == 'toss':
            e.update(k='toss', speed=math.hypot(*vel))
        else:
            e.update(k='hit', speed=math.hypot(*vel), spin=math.hypot(*rr) / 360, top=top_back(vel, rr), vel=vel, rr=rr)
        ev.append(e)

    if text is None:
        from .logstore import open_text      # kept compressed (ALL-….log.xz or .gz) or plain
        with open_text(path) as f:
            lines = f.readlines()
    else:
        lines = io.StringIO(text, newline=None).readlines()      # line ends read as open() reads them
    if lines and not lines[-1].endswith('\n'):
        lines.pop()     # a log copied while the game writes it can end halfway through a line: read it at the next import
    for line in lines:
        if block is not None:
            if line.startswith('\t'):
                k, _, val = line.strip().partition(':')
                if k in ('position', 'velocity', 'rotationRate'):
                    mm = VEC.search(val)
                    block[k] = v3(mm.group(1)) if mm else None
                elif k == 'gameTime':
                    block[k] = float(val)
                elif k == 'pongGameCollisionType':
                    block['type'] = val.strip()
                elif k == 'relativeSender':
                    block[k] = val.strip()
                continue
            close_block()
        t = TS.match(line)
        if t:
            date = f'{t[3]}-{t[1]}-{t[2]}'
            clock = t[4]
            if t[5]:
                ms = int(t[5])
        if 'MyCollision:' in line:
            block = {'ms': ms}
            continue
        if 'from opponent: pos:' in line:
            mm = REMOTE.search(line)
            if mm and m is not None and pt is not None:
                remote(mm[1], v3(mm[2]), v3(mm[3]), v3(mm[4]))
            continue
        if 'Dynamic Collision...' in line:
            pending_post = 'wait'
            continue
        if 'ELO' in line and m is None:
            text = line.replace('\\', '')
            mm = SELF.search(text)
            if mm:
                self_id = mm[1]
            mm = SNAPSHOT.search(text)
            if mm:
                ids, elos = re.findall(r'\d+', mm[1]), re.findall(r'-?\d+', mm[2])
                if len(ids) == len(elos) == 2:
                    snap = {'ids': ids, 'elos': [int(x) for x in elos], 'ranked': '"Ranked":"True"' in text}
            if '"winnerELODiffIfHomeWins"' in text and _field(text, 'Winner') == '-1':
                got = {k: _field(text, k) for k in STAKES}
                if all(got.values()):
                    stakes = got
            continue
        if pending_post == 'wait' and 'postCollisionState:' in line:
            mm = POST.search(line)
            pending_post = (v3(mm[1]), v3(mm[2]), v3(mm[3])) if mm else None
            continue
        if '"paddleHand":"' in line:
            hand = 'left' if line.split('"paddleHand":"')[1][:1].upper() == 'L' else 'right'
        elif 'application version' in line:
            mm = VERSION.search(line)
            patch = mm[1] if mm else patch
        elif LEGACY in line:
            legacy = line.split(LEGACY)[1][:1].upper() == 'T'
        elif 'Difficulty' in line and '[AI]' in line:
            mm = LEVEL.search(line)
            if mm and not mm[1]:
                diff = int(mm[2])
            elif mm and m is not None and m['ai']:      # between matches it is the practice AI's
                m['difficulty'] = int(mm[2])
        elif 'against AI' in line:
            ai = 'ActivityEnded' not in line        # said as such a match ends, too: the next one may be online
        elif 'MoveUserIntoPosition(TableSide' in line:
            user_side = line.split('MoveUserIntoPosition(TableSide')[1][0]
        elif 'Setting StrictServingRules from' in line:
            strict = line.strip().endswith('True')
        elif '[matchRunning] from [False] to [True]' in line:
            m = {'log': re.sub(r'\.(xz|gz)\Z', '', path.replace('\\', '/').split('/')[-1]), 'date': date, 'start': clock, 'ai': ai,
                 'difficulty': diff if ai else None, 'patch': patch, 'legacyAI': legacy if ai else None, 'strict': strict, 'you': user_side, 'hand': hand, 'games': [],
                 't0': ms / 1000 if ms is not None else None}
            if not ai:
                m['rating'] = rating(self_id, snap, stakes)
            matches.append(m)
            ai = False
            game = None
            snap = stakes = None
        elif 'adding a round' in line and m is not None:
            game = {'points': []}
            m['games'].append(game)
            score = {'A': 0, 'B': 0}
            pt = {'_ev': []}
        elif m is not None and pt is not None and ('Local Response:Let' in line or 'Local Response:Reset' in line):
            pt = {'_ev': []}          # let/reset: point replayed
        elif m is not None and game is not None and 'Local Response:' in line:
            resp = line.split('Local Response:')[1].strip()
            if resp != 'Continue' and pt is not None:
                pt['reason'] = resp
        elif m is not None and game is not None and 'updating gameScore side' in line:
            parts = line.split()
            side, old, new = parts[-5], int(parts[-3]), int(parts[-1])
            if new == old + 1 and pt is not None:
                pt['score'] = [score['A'], score['B']]
                pt['winner'] = side
                score[side] = new
                game['points'].append(finish_point(pt))
                pt = {'_ev': []}
        elif '[matchRunning] from [True] to [False]' in line and m is not None:
            m['end'] = clock
            m['t1'] = ms / 1000 if ms is not None else None
            m['games'] = [g for g in m['games'] if g['points']]
            for g in m['games']:
                g['score'] = [sum(p['winner'] == 'A' for p in g['points']), sum(p['winner'] == 'B' for p in g['points'])]
            m = game = pt = None
    return matches


if __name__ == '__main__':
    out = []
    for p in sys.argv[1:]:
        out.extend(extract_log(p))
    json.dump(out, sys.stdout)
