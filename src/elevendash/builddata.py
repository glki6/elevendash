"""Write the dashboard's data files ({rows, meta} JSON, one per dataset) from Eleven Table Tennis game logs.
Usage: python -m elevendash.builddata <logs-dir> <out-dir> [<videos.json> [auto|right|left [ai|people]]]   (elevendash build runs it)
Text the page shows is written in English and Traditional Chinese (i18n.T): a field, and the same field with _zh.

It runs once for each side of the dashboard. The first run (ai) writes the datasets that hold every match (matches,
points, replays, shots ...) and every sum over your matches against the AI. The second (people) does the same sums
over your online matches and writes them under the same names with _h added (summary_h, plan_h ...), worded for a
human opponent (voice.py), with three datasets of its own about ratings. Online matches have no AI level, so they all
stand at one made-up level, H_LEVEL, and everything that goes level by level has that one level to go through.

Coordinates are "your view": your half of the table is z < 0, the AI's half z > 0, +x is your right
(checked against video of 2026-11-03: a serve logged at x = +0.67 came to your right).
"""
import glob, json, math, os, sys
from collections import Counter, defaultdict
from . import health, i18n, logstore, names, parsed
from . import kinds as ball_kinds         # "kinds" is a local name in places below
from .i18n import Bi, T, W, join, put
from .i18n import listing as bilist
from .machine import preset as machine_preset, spread as machine_spread
from .metrics import player_metrics, match_metrics, metric_sums, from_sums
from .landing import GAP, call as landing_call

logs_dir, out_dir = sys.argv[1], sys.argv[2]
videos_path = sys.argv[3] if len(sys.argv) > 3 else None
hand_setting = sys.argv[4] if len(sys.argv) > 4 else 'auto'     # 'right', 'left', or 'auto' (from the logs)
PEOPLE = len(sys.argv) > 5 and sys.argv[5] == 'people'           # the online pass: the same sums over your online matches
VS = 'Online' if PEOPLE else 'AI'                                # the matches this pass adds up (a match row's vs)
H_LEVEL = 999                                                    # the level every online match stands at
i18n.set_voice('people' if PEOPLE else None)
os.makedirs(out_dir, exist_ok=True)
r1 = lambda x: None if x is None else round(x, 1)
pc = lambda a, b: round(100 * a / b, 1) if b else None
METRICS = ['serveSpeed', 'serveTop', 'serveBack', 'rallySpeed', 'rallyTop', 'rallyBack', 'serveScore', 'returnScore',
           'thirdBallScore', 'wonAsServer', 'wonAsReturner', 'serveSuccess', 'returnSuccess', 'openUpAttempt',
           'openUpSuccess', 'wonByOppServiceError', 'wonByServe', 'wonByReturn', 'wonByThird', 'wonByFourth', 'wonByLater']
SHOT_ORDER = list(names.STROKES)          # the strokes as names.py names them (not 11hero's)
ENDS = {0: 'your winner', 1: 'AI error', 2: 'your error', 3: 'AI winner', 4: 'other'}

# only files named as the game names its logs: a renamed copy ("ALL-... - Copy.log") would count its matches twice;
# each log once, kept compressed (ALL-….log.xz, or .gz from 1.2) or plain
logs = list(logstore.files(logs_dir).values())
input_meta = {'label': 'Input', 'value': f'{len(logs)} Eleven Table Tennis game logs (ALL-*.log) copied from the Quest'}


def write(name, rows):
    if PEOPLE:
        name += '_h'
    with open(os.path.join(out_dir, name + '.json'), 'w', encoding='utf-8') as f:
        json.dump({'rows': rows, 'meta': [input_meta]}, f, separators=(',', ':'))
    print(f'{name}: {len(rows)} rows, {os.path.getsize(os.path.join(out_dir, name + ".json")) // 1024} KB')


def curve_letter(c, plus, minus):
    """A hit's sidespin (names.curve) as one letter: plus for a ball curving to its hitter's left, minus to the right,
    lower case light and upper case heavy; n no sidespin; - not measured."""
    if c is None:
        return '-'
    if c == 0:
        return 'n'
    letter = plus if c > 0 else minus
    return letter.upper() if abs(c) == 2 else letter


def spin_kind(h):
    """The hit's spin off the bat by names.py: heavy backspin, light backspin, topspin, heavy topspin; None if the log
    has no state after the hit."""
    return names.KIND_NAME.get(h.get('kind'))


def ending(p, you):
    """How a point ended, from who won it first (the score), then from the last shot. A last shot that does not fit
    the score (it landed, yet its player lost the point: a let, a net touch, a shot after the ball was dead) is
    'other', so a won point is never shown as lost."""
    h = p['hits']
    if not h:
        return 4
    last = h[-1]
    end = (0 if last['side'] == you else 3) if last['ok'] else (2 if last['side'] == you else 1)
    if p.get('winner') is not None and (end in (0, 1)) != (p['winner'] == you):
        return 4
    return end


SIDE_OF = names.side_of        # thirds of the table's width; x in your view: + is your right
DEPTH_OF = names.depth_of      # thirds of a half's length: short, middle, long


def zone(x, z):
    """Zone of a bounce in your-view coordinates: (col by your left/right, depth from the net)."""
    return SIDE_OF(x), DEPTH_OF(z)


# ---------------- extract ----------------
M = []   # (match dict, you, ai, points); ai is the other side of the table, the AI or a person
PROBLEMS = {}   # log name -> what looks misread in it (health.py); the command line prints these after a build
# Only matches played to the end count. A match stopped before its end (restarted, quit, or ended in the middle of a
# game: the log has no end for it, or its last game is unfinished) is left out of everything. They are listed here,
# so the page and the command line can say how many were left out. (match dict, points)
STOPPED = []
played_out = lambda m: bool(m.get('end')) and health._finished(m['games'][-1])


READ = (0, 0)   # (logs read, logs taken unchanged from the last build's parsed.sqlite)
if 'PARSED' in globals():       # the second pass is handed what the first one read (cli.do_build)
    M, PROBLEMS, STOPPED = PARSED        # noqa: F821
else:
    # cli.do_build hands the first pass the workspace's parsed.sqlite: logs unchanged since the last build come from it
    cache = parsed.Cache(CACHE) if globals().get('CACHE') else None        # noqa: F821
    for path in logs:
        try:
            found, bad = parsed.read(path, cache)
        except Exception as e:      # a line the reader did not expect: leave this log out and say so, keep the others
            PROBLEMS[logstore.name_of(path)] = [health.note(f'could not be read ({type(e).__name__}) and was left out',
                                                            f'無法讀取（{type(e).__name__}），已略過')]
            continue
        if bad:
            PROBLEMS[logstore.name_of(path)] = bad
        for m in found:
            m['games'] = [g for g in m['games'] if g['points']]
            if not m['games']:
                continue
            pts = [p for g in m['games'] for p in g['points']]
            you = m['you']
            M.append((m, you, 'B' if you == 'A' else 'A', pts))
    if cache is not None:
        cache.keep_only(logstore.name_of(p) for p in logs)
        READ = (cache.read_n, cache.kept_n)
        cache.close()
    # the same match twice (a log copied in twice under another name, two logs that overlap): the fuller one counts
    best = {}
    for t in M:
        k = (t[0]['date'], t[0]['start'])
        if k not in best or (played_out(t[0]), len(t[3])) > (played_out(best[k][0]), len(best[k][3])):
            best[k] = t
    M = sorted(best.values(), key=lambda t: (t[0]['date'], t[0]['start']))
    if 'ONLY' in globals():     # a dashboard of some matches (elevendash share): the rest are left out before anything is counted
        M = [t for t in M if f"{t[0]['date']} {t[0]['start']}" in ONLY]     # noqa: F821
    STOPPED = [(t[0], t[3]) for t in M if not played_out(t[0])]
    M = [t for t in M if played_out(t[0])]
    # a match against the AI with no level (no "[AI] Difficulty:" line before it in its log): every AI number is kept by
    # level, so it is left out rather than put at a level guessed, and its log's problems say so (health.check_log)
    M = [t for t in M if not (t[0]['ai'] and t[0].get('difficulty') is None)]

# Every hit gets its names here (names.py: its spin kind, stroke, sidespin), from the ball as the log measured it off the
# bat. extract.py's own shot names are 11hero's and stay for the 11hero metrics only. Both passes do it; it is the same
# for the same hit.
for _m, _you, _ai, _pts in M:
    for _p in _pts:
        names.describe_point(_p)

# Your paddle hand decides which side is your backhand. The game's paddle settings say which hand holds the paddle;
# the hand used in most AI matches counts, unless the workspace sets one (elevendash config hand=left).
if hand_setting in ('right', 'left'):
    HAND = hand_setting
else:
    HAND = (Counter(m['hand'] for m, *_ in M if m['ai'] and m.get('hand')).most_common(1) or [('right', 0)])[0][0]
BH, FH = ('left', 'right') if HAND == 'right' else ('right', 'left')     # your backhand and forehand side, as you face the AI

matches, serves, points, shot_mix, replay = [], [], [], [], []
# the sums below cover this pass's matches only: those against the AI, or in the online pass those against people
level_items = defaultdict(list)          # level -> [(you, point)]
day_items = defaultdict(list)            # date -> [(match row, you, points)]
scope_items = {}                         # match key -> (you, points)
day_n = Counter()


def mix_rows(scope, items):
    acc = defaultdict(lambda: [0, 0, 0.0, 0.0, 0])
    tot = Counter()
    for you, p in items:
        for h in p['hits']:
            if h['serve'] or not h.get('stroke'):        # a hit the log has no state after has no stroke
                continue
            who = 'You' if h['side'] == you else 'AI'
            a = acc[(who, h['stroke'])]
            a[0] += 1; a[1] += h['ok']; a[2] += h['speed']; a[3] += h['spin']; a[4] += h['win']
            tot[who] += 1
    rows = []
    for who in ('You', 'AI'):
        for s in SHOT_ORDER:
            a = acc.get((who, s))
            if not a:
                continue
            rows.append({'key': f'{scope}|{who}|{s}', 'scope': scope, 'who': who, 'shot': s, 'shots': a[0],
                         'share': pc(a[0], tot[who]), 'landed': pc(a[1], a[0]), 'speed': r1(a[2] / a[0]),
                         'spin': r1(a[3] / a[0]), 'winners': a[4]})
    return rows


def expected(mine, theirs):
    """The share of matches a player rated `mine` wins against one rated `theirs`, by the usual rating formula. The
    game's own rating changes follow it: in the logs a ranked match is worth 32 x (1 - this) to its winner."""
    return 1 / (1 + 10 ** ((theirs - mine) / 400))


SHOT_CODE = {'Serve': 'S', 'Drive': 'D', 'Loop': 'L', 'Push': 'P', 'Chop': 'C', None: '-'}      # names.stroke; - not measured


def contact_fields(p, you, sx):
    """Every ball contact of a point from the serve on, as the replay's fields (see replay_track), none left out, each
    with the ball's velocity off the bat at the latest hit so far, as logged (None before any)."""
    tr = [e for e in (p.get('track') or []) if e['k'] != 'toss']
    first = next((i for i, e in enumerate(tr) if e['k'] == 'hit'), None)
    if first is None:
        return []
    tr = tr[first:]
    t0, last, hi, out, vel = tr[0]['gt'], 0, 0, [], None
    v3 = lambda v, k: [round(v[0] * sx * k), round(v[1] * k), round(v[2] * sx * k)] if v and any(v) else ['', '', '']
    for e in tr:
        t = max(last, round((e['gt'] - t0) * 1000))
        last = t
        x, y, z = e['pos']
        k = {'hit': 'h', 'table': 'b', 'net': 'n'}.get(e['k'], 'o')
        f = [k, round(x * sx * 100), round(z * sx * 100), round(y * 100), t]
        if k == 'h':
            h = p['hits'][hi]
            hi += 1
            f += ['y' if e['side'] == you else 'a', round(h['speed'] * 10), round(h['top']), SHOT_CODE[h['stroke']], int(h['ok'])]
            vel = e.get('vel')
        f += v3(e.get('pre'), 10)
        if k == 'h':
            f += v3(vel, 10) + v3(e.get('rr'), 1 / 360)
        out.append((f, vel))
    return out


def replay_track(p, you, sx):
    """One point for the replay: every ball contact from the serve on, as 'kind,x,z,y,t' joined by ';'.
    Your view, in cm and 1/1000 s from the serve. kind: h bat, b table, n net, o anything else (nearly always the floor),
    x where the ball was heading when the log stops (estimated, not logged). A bat contact adds: y or a (you or the
    opponent), speed in 0.1 m/s, topspin (+) or backspin (-) in r/s, shot letter, and 1 if the shot landed.
    Then, for the 3D view, every logged contact ends with the ball's velocity as it arrived (x, y up, z; 0.1 m/s), and
    a bat contact with two more triples: its velocity just after the hit, and its spin just after it (the turning axis
    times r/s). A triple the log does not have is left empty (an online opponent's hit has no arriving velocity)."""
    out, last, vel = [], 0, None
    for f, v in contact_fields(p, you, sx):
        if f[4] - last > GAP:       # a contact long after the rally (the ball rolling away): not part of the point
            break
        last, vel = f[4], v
        out.append(f)
        if f[0] == 'o':
            break
    if not out:
        return None
    end = out[-1]
    if end[0] != 'o':               # the log stops in mid-air: carry the ball on the way it was going for 0.4 s
        if end[0] == 'h' and vel:
            dx, dz = vel[0] * sx * 0.4, vel[2] * sx * 0.4
        else:
            a = next((f for f in reversed(out[:-1]) if f[4] < end[4]), None)
            dt = (end[4] - a[4]) / 1000 if a else 0
            dx, dz = ((end[1] - a[1]) / 100 / dt * 0.4, (end[2] - a[2]) / 100 / dt * 0.4) if dt else (0, 0)
        out.append(['x', round(end[1] + dx * 100), round(end[2] + dz * 100), end[3], end[4] + 400])
    return ';'.join(','.join(map(str, f)) for f in out)


# ---------------- every shot of yours, for the shot explorer ----------------
# One record for each shot you hit, and one for each ball that beat you without a touch (shot X). It says what came
# at you (the opponent's shot, its speed and spin off their bat, where it bounced on your half), what you did with it
# and, for a miss, how it ended (landing.call, the replay's landing call). In your view: your half is z below 0 and
# your shots travel to z above 0.
# up is the angle the ball left your bat at, above level, in tenths of a degree; cz is where you met it, in cm from the net.
# lx, lz is where a shot of yours that landed bounced on the far half, in cm (lz is from the net).
# Every name is names.py's, and the same for both players: shot and inShot the stroke (D drive, L loop, P push, C chop,
# S serve, - not measured, X a ball you never touched); kind your shot's spin off the bat (B heavy backspin, b light
# backspin, t topspin, T heavy topspin, - not measured); sd and inSd the sidespin of your shot and of the ball that came,
# in r/s, + when it curves to its hitter's left (the opponent's left is your right); sk your shot's sidespin by how far
# it bends the ball (names.curve) as you see it: l or L curving to your left, r or R to your right, lower case light and
# upper case heavy, n none, - not measured.
# cls is the ball that came at you in five letters: its spin kind (as kind), the side it came to (B backhand, M middle, F
# forehand, by thirds of the width), its depth on your half (s short, h middle, l long, by thirds), its pace (f fast,
# names.FAST m/s or more, s slower), and its sidespin (b or B curving toward your backhand side, f or F toward your
# forehand side, lower case light and upper case heavy, n none); - where the log does not say.
FAST = names.FAST
SHOT_FIELDS = ['n', 'role', 'shot', 'ok', 'miss', 'speed', 'top', 'win', 'cx', 'cy', 'inShot', 'inSpeed', 'inTop', 'bx', 'bz',
               'since', 'rise', 'cls', 'up', 'cz', 'lx', 'lz', 'kind', 'sd', 'inSd', 'sk']


def shot_records(p, you, sx):
    tr = [e for e in (p.get('track') or []) if e['k'] != 'toss']
    first = next((i for i, e in enumerate(tr) if e['k'] == 'hit'), None)
    hits = p['hits']
    if first is None or not hits:
        return []
    tr = tr[first:]
    at = [i for i, e in enumerate(tr) if e['k'] == 'hit']
    if len(at) != len(hits):
        return []
    out, fields = [], [f for f, _ in contact_fields(p, you, sx)]

    def incoming(r, j, contact):
        """Fill in what came at you: the opponent's shot j, and its first bounce on your half."""
        prev = hits[j]
        b = next((e for e in tr[at[j] + 1:at[j + 1] if j + 1 < len(at) else len(tr)] if e['k'] == 'table' and e['side'] == you), None)
        r.update(inShot=SHOT_CODE[prev['stroke']], inSpeed=round(prev['speed'] * 10), inTop=round(prev['top']))
        if prev.get('sd') is not None:
            r['inSd'] = round(prev['sd'])
        if b:
            r.update(bx=round(b['pos'][0] * sx * 100), bz=round(b['pos'][2] * sx * 100))
        x = b['pos'][0] * sx if b else contact
        side = '-' if x is None else SIDE_OF(x)
        depth = names.DEPTH_LETTER[DEPTH_OF(b['pos'][2])] if b else '-'
        # its sidespin in your view: + curves to its hitter's left, which is your right
        curve = curve_letter(prev.get('curve'), *(('f', 'b') if FH == 'right' else ('b', 'f')))
        r['cls'] = ((prev.get('kind') or '-') + {BH: 'B', FH: 'F', 'middle': 'M', '-': '-'}[side] + depth
                    + ('f' if prev['speed'] >= FAST else 's') + curve)
        return b

    for i, h in enumerate(hits):
        if h['side'] != you:
            continue
        e = tr[at[i]]
        r = {'n': h['n'], 'role': 'S' if i == 0 else 'R' if i == 1 else 'A', 'shot': SHOT_CODE[h['stroke']], 'ok': int(h['ok']),
             'miss': '' if h['ok'] else landing_call(fields, at[i]) or 'o', 'speed': round(h['speed'] * 10),
             'top': round(h['top']), 'win': int(bool(h.get('win'))), 'cx': round(e['pos'][0] * sx * 100), 'cy': round(e['pos'][1] * 100),
             'cz': round(e['pos'][2] * sx * 100), 'kind': h.get('kind') or '-', 'sk': curve_letter(h.get('curve'), 'l', 'r')}
        if h.get('sd') is not None:
            r['sd'] = round(h['sd'])
        v = e.get('vel')
        if v and any(v):
            r['up'] = round(math.degrees(math.atan2(v[1], math.hypot(v[0], v[2]))) * 10)
        if h['ok']:         # its first bounce on the far half
            land = next((a for a in tr[at[i] + 1:at[i + 1] if i + 1 < len(at) else len(tr)]
                         if a['k'] == 'table' and a['side'] != you and a.get('pos')), None)
            if land:
                r.update(lx=round(land['pos'][0] * sx * 100), lz=round(land['pos'][2] * sx * 100))
        if i:
            b = incoming(r, i - 1, e['pos'][0] * sx)
            if b and e.get('gt') and b.get('gt'):
                r['since'] = max(0, round((e['gt'] - b['gt']) * 1000))      # from the bounce to your bat, in 1/1000 s
            if e.get('pre') and any(e['pre']):
                r['rise'] = 'r' if e['pre'][1] > 0 else 'f'                 # the ball was still rising, or already falling
        out.append(r)
    last = hits[-1]
    if last['side'] != you and last['ok'] and p['winner'] != you:           # it landed and you never touched it
        r = {'n': last['n'] + 1, 'role': 'R' if len(hits) == 1 else 'A', 'shot': 'X', 'ok': 0, 'miss': 'x', 'win': 0}
        incoming(r, len(hits) - 1, None)
        out.append(r)
    return out


shots, shot_items = [], {}              # the packed rows; match key -> its records, this pass's matches only


# ---------------- session recordings on YouTube ----------------
# videos.json in the workspace lists what was uploaded (always unlisted). A full recording carries, for each log it covers, the
# offset between the app's clock and the video, found from the sound of the ball (youtube/session_video.py). That
# places every point of that log in the video: video seconds = app seconds - lag + audio_start.
def read_videos(path):
    if not path or not os.path.exists(path):
        return []
    with open(path, encoding='utf-8') as f:
        return json.load(f)


VIDEOS = [v for v in read_videos(videos_path) if v.get('kind') in ('full', 'highlights', 'mistakes') and v.get('privacy') == 'unlisted']
video_matches = defaultdict(list)       # video id -> the match rows it shows


def video_time(log, at):
    """(video id, seconds into it) for a moment on a log's app clock, or None. The latest upload that covers it wins."""
    if at is None:
        return None
    for v in reversed(VIDEOS):
        for s in v.get('sync') or []:
            t = at - s['lag'] + v.get('audio_start', 0)
            if s['log'] == log and 0 <= t < v['duration']:
                return v['id'], t
    return None


for m, you, ai, pts in M:
    sx = 1 if you == 'A' else -1
    flip = lambda s: list(s) if you == 'A' else [s[1], s[0]]
    games = [flip(g['score']) for g in m['games']]
    gw = sum(a > b for a, b in games); gl = len(games) - gw
    mid = f"{m['date']} {m['start']}"
    day_n[m['date']] += 1
    pm_you, pm_ai, mm = player_metrics(pts, you), player_metrics(pts, ai), match_metrics(pts)
    won_n = sum(p['winner'] == you for p in pts)
    mshots = []
    row = {'key': mid, 'date': m['date'], 'start': m['start'], 'end': m['end'], 'dayMatch': day_n[m['date']],
           'vs': 'AI' if m['ai'] else 'Online', 'level': m['difficulty'] if m['ai'] else H_LEVEL,
           'result': 'Won' if gw > gl else 'Lost',
           'gamesWon': gw, 'gamesLost': gl, 'score': ', '.join(f'{a}-{b}' for a, b in games),
           'points': len(pts), 'pointsWonN': won_n, 'pointRate': pc(won_n, len(pts)),
           'rallyLength': r1(mm['rallyLength']), 'ballDistance': r1(mm['ballDistance'])}
    for k in METRICS:
        row['you_' + k] = r1(pm_you[k]); row['ai_' + k] = r1(pm_ai[k])
    rt = None if m['ai'] else m.get('rating')
    if rt:      # online: both ratings as the match began, the share of such matches the ratings expect you to win, and
        #         what the match did to yours (nothing when it was not ranked, unknown when the log does not say)
        change = 0 if not rt['ranked'] else rt['win'] if gw > gl else rt['lose']
        row.update(rYou=rt['you'], rOpp=rt['opp'], ranked=int(rt['ranked']), rExp=r1(100 * expected(rt['you'], rt['opp'])),
                   rWin=rt['win'], rLose=rt['lose'], rChange=change)
    matches.append(row)
    for gi, g in enumerate(m['games']):
        for pi, p in enumerate(g['points']):
            sc = flip(p['score'])
            points.append({'key': f'{mid}|{gi + 1}|{pi + 1}', 'match': mid, 'game': gi + 1, 'point': pi + 1,
                           'youBefore': sc[0], 'aiBefore': sc[1], 'won': int(p['winner'] == you),
                           'served': 'You' if p['server'] == you else 'AI', 'hits': len(p['hits']),
                           'ending': ENDS[ending(p, you)]})
            vt = video_time(m['log'], p.get('t0'))
            if vt:      # a link starts 2 s before the toss; a match link 5 s before its first point on video
                points[-1].update(video=vt[0], videoT=max(0, int(vt[1] - 2)))
                if 'video' not in row:
                    row.update(video=vt[0], videoT=max(0, int(vt[1] - 5)))
                    video_matches[vt[0]].append(row)
            trk = replay_track(p, you, sx)
            if trk:
                replay.append({'key': f'{mid}|{gi + 1}|{pi + 1}', 'track': trk})
                mshots.extend(dict(r, at=f'{gi + 1}.{pi + 1}') for r in shot_records(p, you, sx))
            if p['hits']:
                sv = p['hits'][0]
                rb = next((b for b in p['bounces'] if b['side'] != sv['side']), None)
                serves.append({'key': f'{mid}|{gi + 1}|{pi + 1}', 'match': mid, 'server': 'You' if sv['side'] == you else 'AI',
                               'youWon': int(p['winner'] == you), 'landed': int(sv['ok']), 'speed': r1(sv['speed']),
                               'spin': r1(sv['spin']), 'top': r1(sv['top']), 'kind': spin_kind(sv), 'sd': r1(sv.get('sd')),
                               'sk': curve_letter(sv.get('curve'), 'l', 'r'),      # as the server sees it
                               'x': None if not rb else round(rb['pos'][0] * sx, 3),
                               'z': None if not rb else round(rb['pos'][2] * sx, 3)})
    shot_mix.extend(mix_rows(mid, [(you, p) for p in pts]))
    if mshots:      # one row a match: its shots as at,n,role,... (SHOT_FIELDS) joined by semicolons
        shots.append({'key': mid, 'n': len(mshots),
                      's': ';'.join(','.join(str(r.get(f, '')) for f in ['at'] + SHOT_FIELDS) for r in mshots)})
    if m['ai'] != PEOPLE:
        shot_items[mid] = mshots
        level_items[row['level']].extend((you, p) for p in pts)
        day_items[m['date']].append((row, you, pts))
        scope_items[mid] = (you, pts)


# ---------------- aggregates ----------------
def tally(items):
    c = Counter()
    for you, p in items:
        won = p['winner'] == you
        c['pts'] += 1; c['won'] += won
        if p['server'] == you:
            c['sv'] += 1; c['svWon'] += won
        elif p['server']:
            c['rv'] += 1; c['rvWon'] += won
        for h in p['hits']:
            if h['side'] != you:
                continue
            if h['serve']:
                c['serves'] += 1; c['servesOk'] += h['ok']
            else:
                c['rally'] += 1; c['rallyOk'] += h['ok']; c['spd'] += h['speed']
                if h['n'] == 2:
                    c['ret'] += 1; c['retOk'] += h['ok']
        c['hits'] += len(p['hits'])
        if len(p['hits']) >= 3:
            c['p3'] += 1; c['p3Won'] += won
        if not won:
            c['lost'] += 1
            c['lostMiss'] += bool(p['hits']) and p['hits'][-1]['side'] == you and not p['hits'][-1]['ok']
    return c


def rates(c):
    return {'points': c['pts'], 'pointRate': pc(c['won'], c['pts']), 'servePointRate': pc(c['svWon'], c['sv']),
            'returnPointRate': pc(c['rvWon'], c['rv']), 'servesLanded': pc(c['servesOk'], c['serves']),
            'returnsLanded': pc(c['retOk'], c['ret']), 'rallyLanded': pc(c['rallyOk'], c['rally']),
            'reach3Rate': pc(c['p3Won'], c['p3']), 'missShare': pc(c['lostMiss'], c['lost']),
            'rallySpeed': r1(c['spd'] / c['rally']) if c['rally'] else None,
            'rallyLength': r1(c['hits'] / c['pts']) if c['pts'] else None}


def agg(items):
    return rates(tally(items))


# ---------------- per-match sums, for the numbers over any matches you pick ----------------
# One flat row per match (same order as matches): the tally behind rates(), how its points ended (e0-e4, ENDS order),
# and both players' metric sums (metrics.SUMS). The page adds up the rows of the matches picked.
TALLY = ['pts', 'won', 'sv', 'svWon', 'rv', 'rvWon', 'serves', 'servesOk', 'rally', 'rallyOk', 'spd', 'ret', 'retOk',
         'hits', 'p3', 'p3Won', 'lost', 'lostMiss']
match_sums = []
for (m, you, ai, pts), row in zip(M, matches):
    c = tally([(you, p) for p in pts])
    ends = Counter(ending(p, you) for p in pts)
    r = {'key': row['key'], **{f: round(c[f], 3) if isinstance(c[f], float) else int(c[f]) for f in TALLY},
         **{f'e{i}': ends[i] for i in ENDS}}
    for side, pre in ((you, 'you_'), (ai, 'ai_')):
        r.update({pre + k: v for k, v in metric_sums(pts, side).items()})
    match_sums.append(r)


def summary_row(key, label, ms):
    n, w = len(ms), sum(r['result'] == 'Won' for r in ms)
    g, gw = sum(r['gamesWon'] + r['gamesLost'] for r in ms), sum(r['gamesWon'] for r in ms)
    p, pw = sum(r['points'] for r in ms), sum(r['pointsWonN'] for r in ms)
    return {'key': key, 'label': label, 'from': ms[0]['date'], 'to': ms[-1]['date'], 'start': ms[0]['start'],
            'end': ms[-1]['end'], 'matches': n, 'wins': w, 'losses': n - w,
            'matchRate': pc(w, n), 'games': g, 'gamesWon': gw, 'gamesLost': g - gw, 'gameRate': pc(gw, g),
            'points': p, 'pointsWonN': pw, 'pointRate': pc(pw, p)}


def split_sessions(ms, gap_min=45):
    """A session is a run of matches with less than gap_min minutes between one ending and the next starting."""
    from datetime import datetime
    from datetime import timedelta
    ts = lambda d, t: datetime.strptime(f'{d} {t}', '%Y-%m-%d %H:%M:%S')

    def ended(r):          # a match that runs past midnight ends on the next day
        e = ts(r['date'], r['end'])
        return e + timedelta(days=1) if e < ts(r['date'], r['start']) else e

    out = []
    for r in ms:
        if out and (ts(r['date'], r['start']) - ended(out[-1][-1])).total_seconds() < gap_min * 60:
            out[-1].append(r)
        else:
            out.append([r])
    return out


scope_ms = [r for r in matches if r['vs'] == VS]            # the matches this pass adds up
other_ms = [r for r in matches if r['vs'] != VS]
for ms in split_sessions(other_ms):     # the other side's sessions, for the match list: its own pass adds them up
    for i, r in enumerate(ms):
        r['session'] = f"{ms[0]['date']} {ms[0]['start']}"; r['sessionMatch'] = i + 1
# every dataset of sums, in the order written. A pass with no matches of its own (you only play online, or only the
# AI) writes them empty, so nothing of an earlier build is left standing.
SUMS_OF = ['summary', 'sessions', 'session_notes', 'plan', 'plan_trend', 'plan_machine', 'plan_progress', 'plan_history', 'form', 'session_shape', 'form_notes',
           'serve_flow', 'serve_types', 'serve_next', 'serve_notes', 'days', 'shot_groups', 'findings', 'levels', 'insights',
           'zones', 'won_vs_lost'] + (['rating', 'rating_bands', 'rating_notes'] if PEOPLE else [])
if not scope_ms:
    for name in SUMS_OF:
        write(name, [summary_row('online', 'Online', other_ms)] if name == 'summary' and other_ms and not PEOPLE else [])
if scope_ms:
    last_day = scope_ms[-1]['date']
    summary = [summary_row('all', 'All online matches' if PEOPLE else 'All AI matches', scope_ms)]
    mine = [pts for m, pts in STOPPED if bool(m.get('ai')) != PEOPLE]
    summary[0].update(stopped=len(mine), stoppedPoints=sum(len(p) for p in mine))
    for lvl in sorted({r['level'] for r in scope_ms}):
        summary.append(summary_row(f'L{lvl}', 'Online' if PEOPLE else f'Level {lvl}', [r for r in scope_ms if r['level'] == lvl]))
    sessions = split_sessions(scope_ms)
    last_row = summary_row('last', 'Last session', sessions[-1])
    if len(sessions) > 1:
        prev_row = summary_row('prev', 'Session before', sessions[-2])
        for f in ('matchRate', 'gameRate', 'pointRate'):  # change in percentage points against the session before
            last_row[f + 'Change'] = r1(last_row[f] - prev_row[f])
        summary.append(prev_row)
    summary.append(last_row)
    day_row = summary_row('lastDay', 'Last day played', [r for r in scope_ms if r['date'] == last_day])
    day_row['moreThanLast'] = int(day_row['matches'] > last_row['matches'])   # the Overview says the day only when it adds to the session
    summary.append(day_row)
    if other_ms and not PEOPLE:
        summary.append(summary_row('online', 'Online', other_ms))
    # Ratings (the online pass). A rated match is one whose log gave both players' ratings; a ranked one also moved yours.
    rated = [r for r in scope_ms if r.get('rYou') is not None] if PEOPLE else []
    after = lambda r: r['rYou'] + (r['rChange'] or 0)       # your rating once the match was over
    if rated:
        ranked = [r for r in rated if r['ranked']]
        summary[0].update(rating=after(rated[-1]), ratingFirst=rated[0]['rYou'], ratingPeak=max(max(r['rYou'], after(r)) for r in rated),
                          ratingLow=min(min(r['rYou'], after(r)) for r in rated), ratedMatches=len(rated),
                          rankedMatches=len(ranked), rankedWins=sum(r['result'] == 'Won' for r in ranked),
                          rankedRate=pc(sum(r['result'] == 'Won' for r in ranked), len(ranked)),
                          ratingChange=after(rated[-1]) - rated[0]['rYou'])
    write('summary', summary)

    # ---------------- sessions: one row each, compared with your earlier average at the same AI level ----------------
    # (rate field, count of successes, count of tries, label, higher is better)
    MOVERS = [('pointRate', 'won', 'pts', W('Points won'), True),
              ('servePointRate', 'svWon', 'sv', W('Points won on your serve'), True),
              ('returnPointRate', 'rvWon', 'rv', W("Points won on the AI's serve"), True),
              ('servesLanded', 'servesOk', 'serves', W('Serves that landed'), True),
              ('returnsLanded', 'retOk', 'ret', W('Returns that landed'), True),
              ('rallyLanded', 'rallyOk', 'rally', W('Rally shots that landed'), True),
              ('reach3Rate', 'p3Won', 'p3', W('Points won once a point reaches a third shot'), True),
              ('missShare', 'lostMiss', 'lost', W('Lost points that ended on your own miss'), False)]
    COMPARE = ['pointRate', 'servePointRate', 'returnPointRate', 'servesLanded', 'returnsLanded', 'rallyLanded',
               'reach3Rate', 'missShare', 'rallySpeed', 'rallyLength']
    # MIN_Z 1.64: a gap that large turns up by chance about one time in ten in a session of that size
    SMALL_SESSION, MIN_BASE, MIN_TRIES, MIN_Z = 200, 150, 20, 1.64
    p1 = lambda x: f'{x:.1f}%'

    session_rows, session_notes = [], []
    level_before = defaultdict(Counter)       # level -> tally of every earlier session's points at that level
    matches_before = Counter()                # level -> matches in those earlier sessions
    for si, ms in enumerate(sessions):
        skey = f"{ms[0]['date']} {ms[0]['start']}"
        lv = Counter(r['level'] for r in ms).most_common(1)[0][0]
        items = [(scope_items[r['key']][0], p) for r in ms for p in scope_items[r['key']][1]]
        sc, bc = tally(items), level_before[lv]
        has_base = bc['pts'] >= MIN_BASE
        row = {**summary_row(skey, f"{ms[0]['date']} {ms[0]['start'][:5]}", ms), 'n': si + 1, 'date': ms[0]['date'], 'level': lv,
               'levels': ' / '.join(map(str, sorted({r['level'] for r in ms}))), **rates(sc),
               'baseMatches': matches_before[lv] if has_base else None, 'basePoints': bc['pts'] if has_base else None}
        base = rates(bc) if has_base else {}
        for f in COMPARE:
            row['base_' + f] = base.get(f)
            row['d_' + f] = r1(row[f] - base[f]) if base.get(f) is not None and row[f] is not None else None
        for f, *_ in MOVERS:
            row['m_' + f] = 0      # 1 = clearly better than before, -1 = clearly worse
        session_rows.append(row)
        for i, r in enumerate(ms):
            r['session'] = skey; r['sessionMatch'] = i + 1

        notes = []
        wins = [r for r in ms if r['result'] == 'Won']
        if wins:
            which = bilist(r['sessionMatch'] for r in wins)
            scores = join('; ', [f"{r['gamesWon']}–{r['gamesLost']} ({r['score'].replace('-', '–')})" for r in wins], '；')
            notes.append(('good', T('You won matches {which} of {n}: {scores}.' if len(wins) > 1 else 'You won match {which} of {n}: {scores}.',
                                    which=which, n=len(ms), scores=scores)))
        else:
            best = max(ms, key=lambda r: r['pointRate'] or 0)
            notes.append(('note', T('No match won. The closest was match {m} of {n}, lost {score} with {rate} of points.',
                                    m=best['sessionMatch'], n=len(ms), rate=p1(best['pointRate']),
                                    score=f"{best['gamesWon']}–{best['gamesLost']} ({best['score'].replace('-', '–')})")))
        if has_base:
            movers = []
            for f, num, den, label, up_good in MOVERS:
                n, m = sc[den], bc[den]
                if n < MIN_TRIES or m < MIN_TRIES:
                    continue
                # a two-sample test on the pooled share, as the page's gap(): the earlier average is a sample too,
                # not an exact number, so treating it as exact would call far more changes clear than one in ten
                pb, ps = bc[num] / m, sc[num] / n
                pool = (sc[num] + bc[num]) / (n + m)
                se = math.sqrt(pool * (1 - pool) * (1 / n + 1 / m))
                if se and abs(ps - pb) / se >= MIN_Z:
                    movers.append((abs(ps - pb) / se, ps > pb, f, n, label, up_good, ps, pb))
                    row['m_' + f] = 1 if (ps > pb) == up_good else -1
            movers.sort(reverse=True)
            top = movers[:3]
            for want in (True, False):      # never leave out the biggest gain or the biggest drop
                rest = [m for m in movers[3:] if (m[1] == m[5]) == want]
                if rest and not any((m[1] == m[5]) == want for m in top):
                    top[-1] = rest[0]
            for _, up, f, n, label, up_good, ps, pb in top:
                notes.append(('good' if up == up_good else 'bad',
                              T('{label}: {now} of {n}, up from {before} at level {lv} before.' if up else
                                '{label}: {now} of {n}, down from {before} at level {lv} before.',
                                label=label, now=p1(100 * ps), n=f'{n:,}', before=p1(100 * pb), lv=lv)))
            if not movers:
                notes.append(('note', T('Nothing moved far from your earlier level-{lv} average: {now} of points won against {before} before.',
                                        lv=lv, now=p1(row['pointRate']), before=p1(base['pointRate']))))
        else:
            notes.append(('note', T('Your first session at level {lv} in the logs, so there is no earlier average to compare with.', lv=lv)))
        longest = max(((len(p['hits']), r, p) for r in ms for p in scope_items[r['key']][1]), key=lambda t: t[0])
        notes.append(('note', T('Longest point: {shots} shots, in match {m}, which you won.'
                                if longest[2]['winner'] == scope_items[longest[1]['key']][0] else
                                'Longest point: {shots} shots, in match {m}, which you lost.', shots=longest[0], m=longest[1]['sessionMatch'])))
        if sc['pts'] < SMALL_SESSION:
            notes.append(('note', T('Only {pts} points in this session, so its percentages swing easily.', pts=sc['pts'])))
        moved = [r for r in ms if r.get('ranked') and r.get('rChange') is not None]
        if moved:       # online: what the session's ranked matches did to your rating
            a, b = moved[0]['rYou'], after(moved[-1])
            row.update(ratingStart=a, ratingEnd=b, ratingChange=b - a, rankedMatches=len(moved))
            notes.append(('good' if b > a else 'bad' if b < a else 'note',
                          T('Your rating went from {a} to {b} over {n} ranked matches ({d}).' if len(moved) > 1 else
                            'Your rating went from {a} to {b} in the one ranked match ({d}).', a=str(a), b=str(b), n=len(moved),
                            d=f'{b - a:+d}'.replace('-', '−'))))
        for i, (tone, text) in enumerate(notes):
            row = {'key': f'{skey}|{i + 1}', 'session': skey, 'rank': i + 1, 'tone': tone}
            if i == 0 and wins:
                row['inList'] = 1       # the page's match list says it too, so the page leaves it out; the text report keeps it
            session_notes.append(put(row, 'text', text))
        # each match into the earlier average of its own level: a session that mixed levels is set against its main
        # level's average (its row says "85 / 90"), but its matches at another level never count as that level's
        for r in ms:
            level_before[r['level']].update(tally([(scope_items[r['key']][0], p) for p in scope_items[r['key']][1]]))
            matches_before[r['level']] += 1
    write('sessions', session_rows)
    write('session_notes', session_notes)

    # ---------------- training plan ----------------
    # Built for the AI level you have been playing lately. Everything you hit falls in exactly one of five parts
    # (serve; return from the backhand side; return from the middle or forehand side; rally shot against a slower ball;
    # rally shot against a fast ball). Each part is counted on one thing, except the slower ball, which is counted on two
    # that work separately (how often it lands, and how often you hit it firmly), so the estimated gains can be added up.
    #   now    = your recent sessions at that level, pooled (the latest ones holding at least RECENT_POINTS points)
    #   target = what your better matches among those recent ones reach (plan_target)
    #   gain   = tries a match x (target - now) x what one more success is worth in points, from all your points there
    PACE, HARD, RECENT_POINTS, MIN_TARGET = names.FAST, names.HARD, 1000, 40      # m/s, m/s, points, tries
    # A target comes from the same recent matches as now, not from the matches you won: picking matches by their result
    # picks the ones where things went your way, partly by luck, and that sets every target too high; and older matches
    # would hold it back as you improve. Each match's number is pulled toward your average over them, by as much as
    # chance explains: a match with few tries moves little, and when your matches differ no more than chance would make
    # them, they all sit at the average and there is no gap. The target is the number a quarter of those matches reach
    # or beat. An item has no target until TARGET_MATCHES of them have TARGET_TRIES tries.
    TARGET_SHARE, TARGET_MATCHES, TARGET_TRIES, TARGET_PULL_MAX = 0.75, 10, 5, 1000


    def plan_target(tallies, num, den):
        """(the target from 0 to 1, or None; the matches it comes from) for one plan number, from match tallies."""
        ms = [c for c in tallies if c[den] >= TARGET_TRIES]
        if len(ms) < TARGET_MATCHES:
            return None, len(ms)
        avg = sum(c[num] for c in ms) / sum(c[den] for c in ms)
        spread = sum((c[num] / c[den] - avg) ** 2 for c in ms) / len(ms)          # how much the matches differ
        chance = sum(avg * (1 - avg) / c[den] for c in ms) / len(ms)              # how much chance alone would make them
        pull = TARGET_PULL_MAX if spread <= chance else min(TARGET_PULL_MAX, avg * (1 - avg) / (spread - chance))
        xs = sorted((c[num] + pull * avg) / (c[den] + pull) for c in ms)
        at = TARGET_SHARE * (len(xs) - 1)
        lo = int(at)
        return xs[lo] + (xs[min(lo + 1, len(xs) - 1)] - xs[lo]) * (at - lo), len(ms)


    def plan_tally(items):
        c = Counter()
        for you, p in items:
            hits, won = p['hits'], p['winner'] == you
            c['pts'] += 1; c['won'] += won
            if not hits:
                continue
            sv, sx = hits[0], 1 if you == 'A' else -1
            rb = next((b for b in p['bounces'] if b['side'] != sv['side']), None)
            if sv['side'] == you:
                top = sv.get('kind') == 'T'          # heavy topspin: it lands rolling or more and kicks on
                c['sv'] += 1; c['svTop'] += top; c['svTopWon'] += top and won; c['svFlatWon'] += (not top) and won
                if rb:
                    band = {'short': 'svShort', 'middle': 'svMid', 'long': 'svLong'}[DEPTH_OF(rb['pos'][2])]
                    c[band] += 1; c[band + 'Won'] += won
            for i, h in enumerate(hits):
                if h['side'] != you or h['serve'] or i == 0:
                    continue
                ok, pace = h['ok'], h['speed'] >= PACE
                if h['n'] == 2:
                    if rb and SIDE_OF(rb['pos'][0] * sx) == BH:  # the serve came to your backhand side
                        c['bh'] += 1; c['bhOk'] += ok; c['bhWon'] += won; c['bhPace'] += pace
                    else:
                        c['fh'] += 1; c['fhOk'] += ok; c['fhWon'] += won; c['fhOkWon'] += ok and won; c['fhPace'] += pace
                        k = 'fhHard' if h['speed'] >= HARD else 'fhFirm' if pace else 'fhSoft'
                        c[k] += 1; c[k + 'Ok'] += ok; c[k + 'Won'] += won
                elif hits[i - 1]['speed'] >= PACE:
                    c['fast'] += 1; c['fastOk'] += ok; c['fastOkWon'] += ok and won
                else:
                    k = 'easyPace' if pace else 'easySoft'
                    c['easy'] += 1; c['easyOk'] += ok; c['easyOkWon'] += ok and won; c[k] += 1; c[k + 'Ok'] += ok; c[k + 'Won'] += won
        return c


    fr = lambda c, a, b: c[a] / c[b] if c[b] else None       # a share from 0 to 1, or None
    pf = lambda x: '–' if x is None else f'{100 * x:.1f}%'
    # key, title, what is counted, numerator, denominator, what one more success is worth in points, drill
    PLAN = [
        ('easy', W('Put pace on the slower ball'), W("Rally shots hit at 10 m/s or more when the AI's ball comes in under 10 m/s"),
         'easyPace', 'easy', lambda c: (fr(c, 'easyPaceWon', 'easyPace') or 0) - (fr(c, 'easySoftWon', 'easySoft') or 0),
         W("Have slow balls fed to you (the ball machine, or the AI at a low level) and play every one as a firm topspin stroke: "
           "not a push, not a smash. Sets of 20, counting the ones that land. Once 15 land, have the feed moved around.")),
        ('steady', W('Keep the slower ball on the table'), W("Rally shots you land when the AI's ball comes in under 10 m/s"),
         'easyOk', 'easy', lambda c: fr(c, 'easyOkWon', 'easyOk') or 0,
         W("Rally at a steady, firm pace with the ball machine, or with the AI at a level you beat comfortably, and count shots "
           "in a row, starting again at every miss. Aim for runs of 10 before you go back to matches.")),
        ('fast', W('Get the fast ball back'), W("Shots you land when the AI's ball arrives at 10 m/s or more"),
         'fastOk', 'fast', lambda c: fr(c, 'fastOkWon', 'fastOk') or 0,
         W("Have hard balls sent at you and only block them: short stroke, bat angle closed, no backswing. Sets of 20. "
           "Add pace of your own only after 12 go back.")),
        ('bh', W('A firmer backhand return'), W('Points won when the AI serves to your backhand side'),
         'bhWon', 'bh', lambda c: 1.0,
         W("Serve practice to your backhand side only. Return every serve with a short topspin backhand at a corner, firm enough "
           "that it cannot be attacked. Sets of 20 serves.")),
        ('fh', W('Land the other returns'), W("Returns you land when the AI serves to the middle or your forehand side"),
         'fhOk', 'fh', lambda c: fr(c, 'fhOkWon', 'fhOk') or 0,
         W("Serve practice to the middle and your forehand side. Keep attacking, at three-quarter pace, aiming a hand's width "
           "inside the lines. Sets of 20 serves, aiming for 15 on the table.")),
        ('serve', W('Serve with heavy topspin'), W('Serves you hit with heavy topspin'),
         'svTop', 'sv', lambda c: (fr(c, 'svTopWon', 'svTop') or 0) - ((c['svFlatWon'] / (c['sv'] - c['svTop'])) if c['sv'] > c['svTop'] else 0),
         W("Ten minutes of serves on their own: heavy topspin, to both corners, bouncing in the middle of the AI's half rather "
           "than close to the net.")),
    ]


    def plan_why(key, c, m):
        """One or two sentences of evidence for a plan item, from every point at the plan's level (c) over m matches."""
        if key == 'easy':
            a, b = fr(c, 'easyPaceOk', 'easyPace'), fr(c, 'easySoftOk', 'easySoft')
            s = T("When the AI's ball comes in under {pace} m/s and you answer at {pace} m/s or more, you win {firm} of those points. "
                  "When you answer slower, you win {soft}.",
                  pace=PACE, firm=pf(fr(c, 'easyPaceWon', 'easyPace')), soft=pf(fr(c, 'easySoftWon', 'easySoft')))
            if a is not None and b is not None:
                s += (T(' The firmer shot lands {a} of the time and the slower one {b}, so holding back buys no safety.', a=pf(a), b=pf(b))
                      if a >= b - 0.02 else T(' The firmer shot lands {a} of the time, the slower one {b}.', a=pf(a), b=pf(b)))
            return s
        if key == 'steady':
            kw = dict(n=f"{c['easy'] / m:.0f}", pace=PACE, land=pf(fr(c, 'easyOk', 'easy')), won=pf(fr(c, 'easyOkWon', 'easyOk')))
            if (fr(c, 'easyOkWon', 'easyOk') or 0) > 0.5 and c['easy'] > c['fast'] + c['bh'] + c['fh']:
                return T('About {n} of your rally shots a match are against balls under {pace} m/s, more than your returns and your shots '
                         'against fast balls put together, and {land} of them land. When one lands you go on to win the point '
                         '{won} of the time, so every extra ball on the table is worth over half a point.', **kw)
            return T('About {n} of your rally shots a match are against balls under {pace} m/s and {land} of them land. '
                     'When one lands you go on to win the point {won} of the time.', **kw)
        if key == 'fast':
            return T('About {n} balls a match reach you at {pace} m/s or more and you put {back} of them back, against {slow} of slower '
                     'balls. When one does go back, you win the point {won} of the time.',
                     n=f"{c['fast'] / m:.0f}", pace=PACE, back=pf(fr(c, 'fastOk', 'fast')), slow=pf(fr(c, 'easyOk', 'easy')),
                     won=pf(fr(c, 'fastOkWon', 'fastOk')))
        if key == 'bh':
            return T('The AI serves to your backhand side about {n} times a match and you win {won} of those points, against {other} on '
                     'its other serves. The returns land about as often on both sides ({bh} and {fh}), but only {pace_bh} of the backhand '
                     'ones are hit at {pace} m/s or more, against {pace_fh} of the others.',
                     n=f"{c['bh'] / m:.0f}", won=pf(fr(c, 'bhWon', 'bh')), other=pf(fr(c, 'fhWon', 'fh')), bh=pf(fr(c, 'bhOk', 'bh')),
                     fh=pf(fr(c, 'fhOk', 'fh')), pace_bh=pf(fr(c, 'bhPace', 'bh')), pace=PACE, pace_fh=pf(fr(c, 'fhPace', 'fh')))
        if key == 'fh':
            a, b = fr(c, 'fhHardOk', 'fhHard'), fr(c, 'fhFirmOk', 'fhFirm')
            wa, wb = fr(c, 'fhHardWon', 'fhHard'), fr(c, 'fhFirmWon', 'fhFirm')
            if None not in (a, b, wa, wb) and b > a + 0.05 and wb >= wa - 0.03:
                return T('From the middle and forehand side, your returns at {hard} m/s or more land {a} of the time and win {wa} of '
                         'points. At {pace} to {hard} m/s they land {b} and win {wb}: taking a little off costs you nothing.',
                         hard=HARD, pace=PACE, a=pf(a), b=pf(b), wa=pf(wa), wb=pf(wb))
            return T('You land {land} of returns from the middle and forehand side, and win {won} of the points when one lands.',
                     land=pf(fr(c, 'fhOk', 'fh')), won=pf(fr(c, 'fhOkWon', 'fhOk')))
        flat = c['sv'] - c['svTop']
        s = T('Your heavy topspin serves win {top} of points and your other serves {other}.',
              top=pf(fr(c, 'svTopWon', 'svTop')), other=pf(c['svFlatWon'] / flat if flat else None))
        if c['svShort'] >= MIN_TARGET and c['svMid'] >= MIN_TARGET:
            s += T(" Serves that bounce in the third of the AI's half nearest the net win {short}; those in its middle third win {mid}.",
                   short=pf(fr(c, 'svShortWon', 'svShort')), mid=pf(fr(c, 'svMidWon', 'svMid')))
        return s


    recent_pts = Counter()
    for row in session_rows[-5:]:
        recent_pts[row['level']] += row['points']
    plan_level = recent_pts.most_common(1)[0][0]
    # every session with a match at the plan's level, its other matches left out (sess_items): a session is mostly at
    # one level, but one that mixed levels still holds plan-level points, and the plan's totals count them
    lv_sessions = [(row, ms) for row, ms in zip(session_rows, sessions) if any(r['level'] == plan_level for r in ms)]
    sess_items = lambda ms: [(scope_items[r['key']][0], p) for r in ms for p in scope_items[r['key']][1] if r['level'] == plan_level]
    sess_tallies = [(row, plan_tally(sess_items(ms))) for row, ms in lv_sessions]
    # and each of their matches at the plan's level on its own, for the targets
    match_tallies = [[plan_tally([(scope_items[r['key']][0], p) for p in scope_items[r['key']][1]]) for r in ms if r['level'] == plan_level]
                     for _, ms in lv_sessions]
    n_recent, c_recent = 0, Counter()
    while n_recent < len(sess_tallies) and c_recent['pts'] < RECENT_POINTS:
        n_recent += 1
        c_recent.update(sess_tallies[-n_recent][1])
    c_before = Counter()
    for _, c in sess_tallies[:-n_recent]:
        c_before.update(c)
    lv_ms = [r for r in scope_ms if r['level'] == plan_level]
    c_all = plan_tally(level_items[plan_level])
    per_match = c_all['pts'] / len(lv_ms)
    recent_rate = c_recent['won'] / c_recent['pts']
    plan, plan_trend = [], []
    for key, title, metric, num, den, worth, drill in PLAN:
        now, was = fr(c_recent, num, den), fr(c_before, num, den)
        target, t_matches = plan_target([c for cs in match_tallies[len(match_tallies) - n_recent:] for c in cs], num, den)
        tries = c_all[den] / len(lv_ms)
        gain = None if target is None or now is None else max(0.0, tries * (target - now) * worth(c_all))
        move = 0        # 1 = recent sessions clearly above the earlier ones, -1 = clearly below
        if was is not None and now is not None and c_recent[den] >= MIN_TRIES and c_before[den] >= MIN_BASE:
            pool = (c_recent[num] + c_before[num]) / (c_recent[den] + c_before[den])
            se = math.sqrt(pool * (1 - pool) * (1 / c_recent[den] + 1 / c_before[den]))
            move = 0 if not se or abs(now - was) / se < MIN_Z else 1 if now > was else -1
        row = {'key': key, 'now': pc(c_recent[num], c_recent[den]), 'nowTries': c_recent[den],
               'was': pc(c_before[num], c_before[den]), 'all': pc(c_all[num], c_all[den]),
               'target': None if target is None else r1(100 * target), 'targetMatches': t_matches,
               'perMatch': r1(tries), 'gain': None if gain is None else round(gain, 2), 'move': move,
               'status': 'none' if gain is None else 'reached' if now >= target else 'gap'}
        for f, v in (('title', title), ('metric', metric), ('why', plan_why(key, c_all, len(lv_ms))), ('drill', drill)):
            put(row, f, v)
        plan.append(row)
        for row, c in sess_tallies:
            if c[den] >= MIN_TRIES:
                plan_trend.append({'key': f"{key}|{row['n']}", 'item': key, 'session': row['n'], 'sessionKey': row['key'],
                                   'date': row['date'], 'value': pc(c[num], c[den]), 'tries': c[den],
                                   'recent': int(row['n'] >= sess_tallies[-n_recent][0]['n'])})
    plan.sort(key=lambda r: -(r['gain'] or 0))      # stable: equal gains keep the order above
    total_gain = sum(r['gain'] or 0 for r in plan)
    for i, r in enumerate(plan):
        r.update({'rank': i + 1, 'level': plan_level, 'levelMatches': len(lv_ms), 'levelWins': sum(x['result'] == 'Won' for x in lv_ms),
                  'recentSessions': n_recent, 'recentPoints': c_recent['pts'], 'recentRate': r1(100 * recent_rate),
                  'recentFrom': sess_tallies[-n_recent][0]['date'], 'recentTo': sess_tallies[-1][0]['date'],
                  'pointsPerMatch': r1(per_match), 'wonPerMatch': r1(per_match * recent_rate),
                  'shortBy': r1(max(0.0, per_match * (0.5 - recent_rate))), 'totalGain': r1(total_gain)})
    write('plan', plan)
    write('plan_trend', plan_trend)

    # ---------------- plan_machine: each plan item's ball as settings for the game's own ball machine ----------------
    # The ball an item is about, over the same recent sessions as its number now: the AI's slower rally balls (both
    # slower-ball items), its fast ones, its serves to your backhand side, its serves to the middle or your forehand
    # side. Serve with heavy topspin has none. Each ball as it left the AI's bat turns into ball machine settings
    # (machine.py). The balls are split by spin kind as everywhere else on the page (names.py: heavy backspin, light
    # backspin, topspin, heavy topspin; one preset between kinds would throw neither), and each kind that is at least
    # MACHINE_SHARE of the item's balls, with MACHINE_MIN balls or more, gets a preset: each setting the median over its
    # balls, its spread half the width of their middle half, halved again for rally balls (machine.spread; the
    # machine adds up to the spread either way at random).
    # The game runs several presets in turn, or shuffled. Rally balls come as often as the AI's do in your rallies (the
    # median time between two of its shots); serves every 2 s. The machine adds about MACHINE_ADDS seconds of its own to
    # the seconds per launch it is set to (in the logs: 1.18 set gave a ball every 1.38 s, 1.05 gave 1.26, 0.94 gave
    # 1.14), so 'every' is the setting that gives that time between balls.
    # The machine draws each setting on its own, evenly within its spread (the logged launches of the dashboard's
    # presets: quartiles at half the spread either way, no correlation between settings). A rally preset comes from
    # balls the player played, so balls that landed, and in those the settings go together: a ball at the edge of its
    # speed or its elevation has the rest that keeps it on the table. Drawn on its own, the speed or the elevation alone
    # at the edge of the full width sends the ball long or into the net (the flight model of the logs, measured on one
    # player's presets and practice, 2026-12-10); at half of it nearly all land, at the cost of a little variety. So a
    # rally ball's spread is machine.RALLY_SPREAD of that half-width. Serves keep it whole: the flight model reads a
    # serve's two bounces too poorly to say.
    MACHINE_MIN, MACHINE_SHARE, MACHINE_SERVE_EVERY, MACHINE_ADDS = 20, 0.15, 2.0, 0.2
    MACHINE_FIELDS = (('x', 2), ('y', 2), ('z', 2), ('h', 1), ('v', 1), ('speed', 2), ('tb', 1), ('lr', 1))
    MACHINE_BALL = {'easy': 'easy', 'steady': 'easy', 'fast': 'fast', 'bh': 'bh', 'fh': 'fh'}


    def quantile(xs, f):
        at = f * (len(xs) - 1)
        lo = int(at)
        return xs[lo] + (xs[min(lo + 1, len(xs) - 1)] - xs[lo]) * (at - lo)


    def ball_settings(e, sx):
        """A bat contact from a point's track as ball machine settings, mirrored to the frame where you stand at -z."""
        if e.get('vel') is None or e.get('rr') is None:
            return None
        m3 = lambda v: (v[0] * sx, v[1], v[2] * sx)
        return machine_preset(m3(e['pos']), m3(e['vel']), m3(e['rr']))


    machine_balls, machine_gaps = defaultdict(list), []
    for you, p in [it for _, ms in lv_sessions[len(lv_sessions) - n_recent:] for it in sess_items(ms)]:
        hits, sx = p['hits'], 1 if you == 'A' else -1
        trk = [e for e in p.get('track') or [] if e['k'] == 'hit']
        if not hits or len(trk) != len(hits):
            continue
        rb = next((b for b in p['bounces'] if b['side'] != hits[0]['side']), None)
        if hits[0]['side'] != you and rb:
            s = ball_settings(trk[0], sx)
            if s:
                machine_balls['bh' if SIDE_OF(rb['pos'][0] * sx) == BH else 'fh'].append((spin_kind(hits[0]), s))
        for i, h in enumerate(hits):
            if h['side'] != you or h['serve'] or i == 0 or h['n'] == 2:
                continue
            s = ball_settings(trk[i - 1], sx)
            if s:
                machine_balls['fast' if hits[i - 1]['speed'] >= PACE else 'easy'].append((spin_kind(hits[i - 1]), s))
        theirs = [e['gt'] for e, h in zip(trk, hits) if h['side'] != you and not h['serve'] and e.get('gt') is not None]
        machine_gaps += [b - a for a, b in zip(theirs, theirs[1:]) if 0.4 < b - a < 4]
    machine_gaps.sort()
    rally_every = round(quantile(machine_gaps, 0.5), 2) if len(machine_gaps) >= MACHINE_MIN else 1.5
    plan_machine = []
    for key, *_ in PLAN:
        balls = machine_balls.get(MACHINE_BALL.get(key), [])
        kinds = [(k, [s for kk, s in balls if kk == k]) for k in (names.KIND_NAME[c] for c in names.KINDS)]
        kinds = [(k, bs) for k, bs in kinds if len(bs) >= MACHINE_MIN and len(bs) >= MACHINE_SHARE * len(balls)]
        for order, (kind, bs) in enumerate(sorted(kinds, key=lambda t: -len(t[1]))):
            row = {'key': f'{key}|{kind}', 'item': key, 'kind': kind, 'order': order, 'level': plan_level, 'balls': len(bs),
                   'itemBalls': len(balls), 'share': pc(len(bs), len(balls)),
                   'every': round(max(0.3, (MACHINE_SERVE_EVERY if key in ('bh', 'fh') else rally_every) - MACHINE_ADDS), 2)}
            for f, nd in MACHINE_FIELDS:
                xs = sorted(b[f] for b in bs)
                row[f] = round(quantile(xs, 0.5), nd) + 0.0
                row[f + 'Spread'] = round(machine_spread(quantile(xs, 0.25), quantile(xs, 0.75), key), nd) + 0.0
            plan_machine.append(row)
    write('plan_machine', plan_machine)

    # ---------------- plan progress: each item since it joined the list ----------------
    # The plan keeps no history: it is rebuilt from the logs at every update. So the same sums are done again as they would
    # have stood after each earlier session at the plan's level (the sessions up to that one only), which gives every item a
    # state session by session: on the list (1), already working (0: at its target, or worth under PLAN_KEEP points a
    # match) or without a target yet (-). An item joined the list at the first session that put it there. Its number then
    # (the recent sessions as they stood at that session) is set against its number over the sessions played since, with
    # the same one-in-ten rule for calling a change clear. An item joins when its number is low, and a low number is partly
    # bad luck, so some rise afterwards would come without any practice: read a small rise with that in mind.
    PLAN_KEEP = 0.15        # points a match; the page uses the same value to split the list from "Already working"
    sess_n = [sum(r['level'] == plan_level for r in ms) for _, ms in lv_sessions]


    def plan_asof(k):
        """The plan as it stood after session k (an index into sess_tallies): {item: state, gain, and the recent tallies}."""
        rec, n = Counter(), 0
        while n <= k and rec['pts'] < RECENT_POINTS:
            rec.update(sess_tallies[k - n][1])
            n += 1
        tot = Counter()
        for j in range(k + 1):
            tot.update(sess_tallies[j][1])
        m, out = sum(sess_n[:k + 1]), {}
        for key, _title, _metric, num, den, worth, _drill in PLAN:
            now, target = fr(rec, num, den), plan_target([c for cs in match_tallies[k + 1 - n:k + 1] for c in cs], num, den)[0]
            gain = None if target is None or now is None else round(max(0.0, tot[den] / m * (target - now) * worth(tot)), 2)
            state = '-' if gain is None else '0' if now >= target or gain < PLAN_KEEP else '1'
            out[key] = {'state': state, 'gain': gain, 'num': rec[num], 'den': rec[den]}
        return out


    plan_hist = [plan_asof(k) for k in range(len(sess_tallies))]
    for r in plan:      # the last step of the history is the plan itself (a difference is a bug: say so, do not stop)
        if plan_hist[-1][r['key']]['gain'] != r['gain']:
            print(f"warning: plan history ends at {plan_hist[-1][r['key']]['gain']} for {r['key']}, the plan says {r['gain']}",
                  file=sys.stderr)
    plan_progress = []
    for key, title, metric, num, den, worth, drill in PLAN:
        states = ''.join(h[key]['state'] for h in plan_hist)
        run = len(states.rstrip(states[-1]))      # where the latest unbroken run of the current state began
        row = {'key': key, 'level': plan_level, 'state': states[-1], 'states': states, 'ever': int('1' in states),
               'runSession': sess_tallies[run][0]['n'], 'runDate': sess_tallies[run][0]['date'],
               'sessionsKnown': len(states) - states.count('-')}
        if row['ever']:
            e = states.index('1')
            then, since = plan_hist[e][key], Counter()
            for _, c in sess_tallies[e + 1:]:
                since.update(c)
            move = 0
            if then['den'] >= MIN_TRIES and since[den] >= MIN_TRIES:
                pool = (then['num'] + since[num]) / (then['den'] + since[den])
                se = math.sqrt(pool * (1 - pool) * (1 / then['den'] + 1 / since[den]))
                d = since[num] / since[den] - then['num'] / then['den']
                move = 0 if not se or abs(d) / se < MIN_Z else 1 if d > 0 else -1
            row.update({'session': sess_tallies[e][0]['n'], 'sessionKey': sess_tallies[e][0]['key'], 'date': sess_tallies[e][0]['date'],
                        'sessionsOn': states[e:].count('1'), 'sessionsFrom': len(states) - e,
                        'sessionsSince': len(states) - 1 - e, 'matchesSince': sum(sess_n[e + 1:]),
                        'then': pc(then['num'], then['den']), 'thenTries': then['den'], 'thenGain': then['gain'],
                        'since': pc(since[num], since[den]), 'sinceTries': since[den], 'move': move})
        plan_progress.append(row)
    write('plan_progress', plan_progress)
    # plan_history: every item's state after each session at the plan's level, with what it was worth then. The page draws
    # from it when each item joined the plan, whether it left and whether it came back.
    write('plan_history', [{'key': f"{key}|{row['n']}", 'item': key, 'session': row['n'], 'sessionKey': row['key'], 'date': row['date'],
                            'state': h[key]['state'], 'gain': h[key]['gain']}
                           for key, *_ in PLAN for (row, _c), h in zip(sess_tallies, plan_hist)])

    # ---------------- form: your latest matches at a level, and how a session goes from its first match to its last ----------------
    # form: one row per AI match, in order at its level, with the share of matches and of points won over the last 10, 20
    # and 50 matches at that level up to it, each with the range the true share most likely sits in (9 times in 10, Wilson's
    # interval, every match or point taken as a separate try; the same one-in-ten rule as MIN_Z). Empty until the level has that many matches.
    FORM_WINDOWS = (10, 20, 50)


    def likely_range(k, n, z=MIN_Z):
        c, d = k / n + z * z / (2 * n), 1 + z * z / n
        h = z * math.sqrt(k / n * (1 - k / n) / n + z * z / (4 * n * n))
        return r1(100 * max(0.0, (c - h) / d)), r1(100 * min(1.0, (c + h) / d))


    form = []
    for lvl in sorted({r['level'] for r in scope_ms}):
        ms = [r for r in scope_ms if r['level'] == lvl]
        for i, r in enumerate(ms):
            row = {'key': r['key'], 'level': lvl, 'i': i + 1, 'date': r['date'], 'session': r['session']}
            for w in FORM_WINDOWS:
                last = ms[i + 1 - w:i + 1] if i + 1 >= w else []
                for f, k, n in (('m', sum(x['result'] == 'Won' for x in last), len(last)),
                                ('p', sum(x['pointsWonN'] for x in last), sum(x['points'] for x in last))):
                    lo, hi = likely_range(k, n) if n else (None, None)
                    row.update({f'{f}{w}': pc(k, n), f'{f}{w}lo': lo, f'{f}{w}hi': hi})
            form.append(row)
    write('form', form)

    # session_shape: points won in each match against the other matches of the same session at the same level, added up by
    # the match's place in the session. A place is clearly better or worse (move) when a gap that large turns up by chance
    # about one time in ten (MIN_Z), as in the session report.
    SHAPE_PLACES = [(1, 1), (2, 2), (3, 5), (6, 10), (11, 15), (16, 20), (21, 9999)]
    SHAPE_MIN, LATE_FROM, LATE_MIN = 5, 11, 10       # matches for a place to be shown; where late in a session starts; matches for a word on it


    def shape_tally(pairs):
        """pairs: (match, the matches it is set against). Points won against what the others' rate would give."""
        t = {'matches': 0, 'wins': 0, 'points': 0, 'won': 0, 'exp': 0.0, 'var': 0.0}
        for r, rest in pairs:
            pts = sum(x['points'] for x in rest)
            if not pts or not r['points']:
                continue
            e = sum(x['pointsWonN'] for x in rest) / pts
            t['matches'] += 1
            t['wins'] += r['result'] == 'Won'
            t['points'] += r['points']
            t['won'] += r['pointsWonN']
            t['exp'] += e * r['points']
            t['var'] += e * (1 - e) * (r['points'] + r['points'] ** 2 / pts)      # the match's own luck, and the others'
        return t


    def shape_row(key, t):
        se = math.sqrt(t['var']) / t['points'] if t['points'] else 0
        d = (t['won'] - t['exp']) / t['points'] if t['points'] else 0
        return {'key': key, 'matches': t['matches'], 'wins': t['wins'], 'matchRate': pc(t['wins'], t['matches']), 'points': t['points'],
                'rate': pc(t['won'], t['points']), 'rest': r1(100 * t['exp'] / t['points']) if t['points'] else None,
                'diff': r1(100 * d), 'lo': r1(100 * (d - MIN_Z * se)), 'hi': r1(100 * (d + MIN_Z * se)),
                'move': 0 if not se or abs(d) / se < MIN_Z else 1 if d > 0 else -1}


    shape_groups = defaultdict(list)        # the matches of one session at one level
    for r in scope_ms:
        shape_groups[r['session'], r['level']].append(r)
    shape_groups = [g for g in shape_groups.values() if len(g) >= 3]
    session_shape, form_notes = [], []
    for a, b in SHAPE_PLACES:
        t = shape_tally([(r, [x for x in g if x is not r]) for g in shape_groups for r in g if a <= r['sessionMatch'] <= b])
        if t['matches'] >= SHAPE_MIN:
            row = dict(shape_row(f'{a}', t), order=a, to=min(b, max(r['sessionMatch'] for g in shape_groups for r in g)))
            put(row, 'label', T('Match {a}', a=a) if a == b else T('Matches {a} on', a=a) if b > 999 else T('Matches {a} to {b}', a=a, b=b))
            session_shape.append(row)
    write('session_shape', session_shape)
    # two sentences, by fixed rules: the first match of a session, and the matches late in one
    first = next((r for r in session_shape if r['key'] == '1'), None)
    if first:
        gap = T('{d} percentage points', d=f"{abs(first['diff']):.1f}")
        form_notes.append(('good' if first['move'] > 0 else 'bad' if first['move'] < 0 else 'note',
                           T('Your first match of a session runs {gap} above the rest of the session ({n} first matches).', gap=gap, n=first['matches'])
                           if first['move'] > 0 else
                           T('Your first match of a session runs {gap} below the rest of the session ({n} first matches): a longer warm-up may be worth points.',
                             gap=gap, n=first['matches']) if first['move'] < 0 else
                           T('No warm-up effect: your first match of a session is within chance of the rest of it ({n} first matches).', n=first['matches'])))
    late = shape_tally([(r, [x for x in g if x['sessionMatch'] < LATE_FROM]) for g in shape_groups for r in g if r['sessionMatch'] >= LATE_FROM])
    if late['matches'] >= LATE_MIN:
        lr = shape_row('late', late)
        gap = T('{d} percentage points', d=f"{abs(lr['diff']):.1f}")
        form_notes.append(('bad' if lr['move'] < 0 else 'good' if lr['move'] > 0 else 'note',
                           T('From match {a} of a session on you win {gap} fewer of the points than in its first {b} matches ({n} matches): the sign of tiring.',
                             a=LATE_FROM, b=LATE_FROM - 1, gap=gap, n=lr['matches']) if lr['move'] < 0 else
                           T('From match {a} of a session on you win {gap} more of the points than in its first {b} matches ({n} matches): you play yourself in.',
                             a=LATE_FROM, b=LATE_FROM - 1, gap=gap, n=lr['matches']) if lr['move'] > 0 else
                           T('No sign of tiring: from match {a} of a session on, your points won stay within chance of its first {b} matches ({n} matches).',
                             a=LATE_FROM, b=LATE_FROM - 1, n=lr['matches'])))
    else:
        form_notes.append(('note', T('Too few long sessions to say anything about tiring: {n} matches came after the first {b} of a session.',
                                     n=late['matches'], b=LATE_FROM - 1)))
    write('form_notes', [put({'key': str(i + 1), 'rank': i + 1, 'tone': tone}, 'text', text) for i, (tone, text) in enumerate(form_notes)])


    # ---------------- serves and returns, level by level ----------------
    # who 'recv' = points the AI served, 'serve' = points you served. Sides are as you face the AI; for the AI's serves your
    # left is your backhand side. Depth is the first bounce on the receiver's half, by thirds of it (names.py): short is
    # the third nearest the net, then middle, then long. Spin is the serve's kind off the bat (names.py). Sidespin is how far
# the serve bends (names.curve: none, light, heavy) and the way it curves: as you see it for your serves, toward your
# backhand or forehand side for the opponent's. It is a breakdown of its own, not part of a serve type.
    # Every point falls in one of five stages, in the order a point runs:
    #   recv:  miss = return missed or serve not touched | next = lost to the AI's third ball (not reached, or missed)
    #          | lostLater | wonLater | early = won by the return (not reached, or the AI missed it) or an AI service fault
    #   serve: miss = serve missed | next = lost on your third ball (the return not reached, or the third ball missed)
    #          | lostLater | wonLater | early = won by the serve or the third ball (not reached, or the AI missed it)
    STAGES = ['miss', 'next', 'lostLater', 'wonLater', 'early']
    MIN_ROW, MIN_NOTE = 30, 50
    SIDE_ORDER, DEPTH_ORDER = ['left', 'middle', 'right'], ['short', 'middle', 'long']
    SPIN_ORDER = [names.KIND_NAME[c] for c in reversed(names.KINDS)]      # heavy topspin first
    CURVE_ORDER = {'recv': ['n', 'b', 'B', 'f', 'F'], 'serve': ['n', 'l', 'L', 'r', 'R']}
    CURVE_CAP = {'recv': {'n': W('No sidespin'), 'b': W('Light sidespin, curving toward your backhand side'),
                          'B': W('Heavy sidespin, curving toward your backhand side'),
                          'f': W('Light sidespin, curving toward your forehand side'),
                          'F': W('Heavy sidespin, curving toward your forehand side')},
                 'serve': {'n': W('No sidespin'), 'l': W('Light sidespin, curving to your left'),
                           'L': W('Heavy sidespin, curving to your left'), 'r': W('Light sidespin, curving to your right'),
                           'R': W('Heavy sidespin, curving to your right')}}
    RECV_ORDER = [BH, 'middle', FH]          # the AI's serves, by the side they come to: backhand first
    RECV_SIDE = {BH: W('Backhand side'), 'middle': W('Middle'), FH: W('Forehand side')}
    SERVE_SIDE = {'left': W('To your left'), 'middle': W('To the middle'), 'right': W('To your right')}
    SERVE_SIDE_LOW = {'left': W('to your left'), 'middle': W('to the middle'), 'right': W('to your right')}
    LAND_SIDE = {'left': W('your left'), 'middle': W('the middle'), 'right': W('your right')}
    LAND_SIDE_CAP = {'left': W('Your left'), 'middle': W('The middle'), 'right': W('Your right')}
    SPIN_WORD = {'heavy topspin': W('heavy topspin'), 'topspin': W('topspin'), 'light backspin': W('light backspin'),
                 'heavy backspin': W('heavy backspin')}
    SPIN_CAP = {'heavy topspin': W('Heavy topspin'), 'topspin': W('Topspin'), 'light backspin': W('Light backspin'),
                'heavy backspin': W('Heavy backspin')}
    DEPTH_WORD = {'short': W('short'), 'middle': W('middle third'), 'long': W('long')}
    DEPTH_CAP = {'short': W('Short'), 'middle': W('Middle third'), 'long': W('Long')}
    # speeds in the bands of names.py, the same for your returns and the AI's
    _e = names.SPEED_EDGES
    RETURN_BANDS = ([(0, _e[0], T('Under {a} m/s', a=_e[0]))] + [(a, b, T('{a} to {b} m/s', a=a, b=b)) for a, b in zip(_e, _e[1:])]
                    + [(_e[-1], 999, T('{a} m/s or more', a=_e[-1]))])
    AI_RETURN_BANDS = RETURN_BANDS
    lower = lambda b: b.map(lambda s: s[:1].lower() + s[1:], lambda s: s)      # a label inside a sentence
    rbi = lambda r, f: Bi(r[f], r.get(f + '_zh'))                               # a row's text in both languages
    band_of = lambda v, bands: next(i for i, (lo, hi, _) in enumerate(bands) if lo <= v < hi)


    def stage_of(hits, serving, won):
        n, ok = len(hits), hits[-1]['ok']
        if n == 1:
            return ('early' if ok else 'miss') if serving else ('miss' if ok else 'early')
        if n == 2:
            return ('next' if ok else 'early') if serving else ('early' if ok else 'miss')
        if n == 3:
            return ('early' if ok else 'next') if serving else ('next' if ok else 'early')
        if n == 4:
            return ('lostLater' if ok else 'early') if serving else ('wonLater' if ok else 'next')
        return 'wonLater' if won else 'lostLater'


    def sr_tally(items):
        """Counters keyed (who, table, key): flow groups, serve types, and what the next shot looked like."""
        ST = defaultdict(Counter)
        for you, p in items:
            hits, won = p['hits'], p['winner'] == you
            if not hits:
                continue
            sv, sx = hits[0], 1 if you == 'A' else -1
            serving = sv['side'] == you
            who = 'serve' if serving else 'recv'
            rb = next((b for b in p['bounces'] if b['side'] != sv['side']), None)
            st, kind = stage_of(hits, serving, won), spin_kind(sv)
            groups = [('all', 'all')] + ([('spin', kind)] if kind else [])     # a serve the log has no state after: no kind
            # its sidespin: as you see your own serve; the opponent's toward your backhand or forehand side
            curve = curve_letter(sv.get('curve'), *(('l', 'r') if serving else ('f', 'b') if FH == 'right' else ('b', 'f')))
            if curve != '-':
                groups.append(('curve', curve))
            if rb:
                side, depth = SIDE_OF(rb['pos'][0] * sx), DEPTH_OF(rb['pos'][2])
                groups += [('side', side), ('depth', depth)] + ([('type', (side, kind, depth))] if kind else [])
            for g, v in groups:
                c = ST[who, g, v]
                c['n'] += 1; c['won'] += won; c[st] += 1; c['speed'] += sv['speed']
                c['untouched'] += (not serving) and len(hits) == 1 and sv['ok']
                if len(hits) > 1:
                    r = hits[1]
                    c['ret'] += 1; c['retOk'] += r['ok']; c['retSpeed'] += r['speed']
                if len(hits) > 2:
                    c['third'] += 1; c['thirdOk'] += hits[2]['ok']
            if len(hits) < 2:
                continue
            r = hits[1]
            if not serving:                 # your return: its pace, and where it landed
                c = ST[who, 'pace', band_of(r['speed'], RETURN_BANDS)]
                c['n'] += 1; c['won'] += won; c['ok'] += r['ok']
                land = next((b for b in p['bounces'] if b['by'] == you and b['side'] != you), None) if r['ok'] else None
                if land:
                    for g, v in (('land-depth', DEPTH_OF(land['pos'][2])), ('land-side', SIDE_OF(land['pos'][0] * sx))):
                        c = ST[who, g, v]
                        c['n'] += 1; c['won'] += won
            elif r['ok']:                   # the AI's return of your serve: its pace and where it landed, and your third ball
                third_ok = len(hits) > 2 and hits[2]['ok']
                land = next((b for b in p['bounces'] if b['by'] != you and b['side'] == you), None)
                for g, v in [('pace', band_of(r['speed'], AI_RETURN_BANDS))] + ([('zone', (SIDE_OF(land['pos'][0] * sx), DEPTH_OF(land['pos'][2])))] if land else []):
                    c = ST[who, g, v]
                    c['n'] += 1; c['won'] += won; c['third'] += len(hits) > 2; c['thirdOk'] += third_ok
        return ST


    def type_label(who, side, kind, depth):
        return join(', ', [(RECV_SIDE if who == 'recv' else SERVE_SIDE)[side], SPIN_WORD[kind], DEPTH_WORD[depth]], '、')


    serve_flow, serve_types, serve_next, serve_notes = [], [], [], []
    for lvl in sorted(level_items):
        ST = sr_tally(level_items[lvl])
        for who in ('recv', 'serve'):
            tot = ST[who, 'all', 'all']
            if not tot['n']:
                continue
            side_names = RECV_SIDE if who == 'recv' else SERVE_SIDE
            order = 0
            flow = {}
            for g, values, name in (('all', ['all'], lambda v: W("All the AI's serves") if who == 'recv' else W('All your serves')),
                                    ('side', RECV_ORDER if who == 'recv' else SIDE_ORDER, lambda v: side_names[v]),
                                    ('spin', SPIN_ORDER, lambda v: SPIN_CAP[v]),
                                    ('depth', DEPTH_ORDER, lambda v: DEPTH_CAP[v]),
                                    ('curve', CURVE_ORDER[who], lambda v: CURVE_CAP[who][v])):
                # sidespin is shown when at least two of its rows have enough serves: a player whose serves (or whose
                # opponent's, as the AI's) carry none would get one row the same as all of them
                if g == 'curve' and sum(ST[who, g, v]['n'] >= MIN_ROW for v in values) < 2:
                    continue
                for v in values:
                    c = ST[who, g, v]
                    if c['n'] < (1 if g == 'all' else MIN_ROW):
                        continue
                    order += 1
                    row = {'key': f'{lvl}|{who}|{g}|{v}', 'level': lvl, 'who': who, 'group': g, 'value': v, 'order': order,
                           'n': c['n'], 'pointRate': pc(c['won'], c['n']), **{s: pc(c[s], c['n']) for s in STAGES},
                           'untouched': pc(c['untouched'], c['n']) if who == 'recv' else None,
                           'speed': r1(c['speed'] / c['n']), 'returnsLanded': pc(c['retOk'], c['ret']),
                           'returnSpeed': r1(c['retSpeed'] / c['ret']) if c['ret'] else None,
                           'thirdLanded': pc(c['thirdOk'], c['third']) if who == 'serve' else None}
                    serve_flow.append(put(row, 'label', name(v)))
                    flow[g, v] = row
            landed = sum(c['n'] for (w, g, v), c in ST.items() if w == who and g == 'type')
            types = []
            for (w, g, v), c in ST.items():
                if w != who or g != 'type' or c['n'] < MIN_ROW:
                    continue
                side, kind, depth = v
                types.append(put({'key': f'{lvl}|{who}|{side}|{kind}|{depth}', 'level': lvl, 'who': who, 'side': side, 'spin': kind, 'depth': depth,
                                  'n': c['n'], 'share': pc(c['n'], landed),
                                  'speed': r1(c['speed'] / c['n']), 'returnsLanded': pc(c['retOk'], c['ret']),
                                  'returnSpeed': r1(c['retSpeed'] / c['ret']) if c['ret'] else None,
                                  'thirdLanded': pc(c['thirdOk'], c['third']) if who == 'serve' else None, 'pointRate': pc(c['won'], c['n'])},
                                 'label', type_label(who, side, kind, depth)))
            types.sort(key=lambda r: (-r['pointRate'], -r['n']))
            for i, r in enumerate(types):
                r['rank'] = i + 1
            serve_types.extend(types)

            nxt = []
            bands = RETURN_BANDS if who == 'recv' else AI_RETURN_BANDS
            pace_n = sum(ST[who, 'pace', i]['n'] for i in range(len(bands)))
            for i, (_, _, label) in enumerate(bands):
                c = ST[who, 'pace', i]
                if c['n']:
                    nxt.append(put({'key': f'{lvl}|{who}|pace|{i}', 'kind': 'pace', 'n': c['n'], 'share': pc(c['n'], pace_n),
                                    'landed': pc(c['ok'], c['n']) if who == 'recv' else pc(c['thirdOk'], c['third']),
                                    'pointRate': pc(c['won'], c['n'])}, 'label', label))
            if who == 'recv':
                for g, values, name in (('land-depth', DEPTH_ORDER, lambda v: DEPTH_CAP[v]), ('land-side', SIDE_ORDER, lambda v: SERVE_SIDE[v])):
                    gn = sum(ST[who, g, v]['n'] for v in values)
                    for v in values:
                        c = ST[who, g, v]
                        if c['n'] >= MIN_ROW:
                            nxt.append(put({'key': f'{lvl}|{who}|{g}|{v}', 'kind': g, 'n': c['n'], 'share': pc(c['n'], gn),
                                            'landed': None, 'pointRate': pc(c['won'], c['n'])}, 'label', name(v)))
            else:
                zones_ = [(v, c) for (w, g, v), c in ST.items() if w == who and g == 'zone' and c['n'] >= MIN_ROW]
                zn = sum(c['n'] for (w, g, v), c in ST.items() if w == who and g == 'zone')
                for v, c in sorted(zones_, key=lambda t: -t[1]['won'] / t[1]['n']):
                    nxt.append(put({'key': f'{lvl}|{who}|zone|{v[0]}|{v[1]}', 'kind': 'zone', 'n': c['n'], 'share': pc(c['n'], zn),
                                    'landed': pc(c['thirdOk'], c['third']), 'pointRate': pc(c['won'], c['n'])},
                                   'label', join(', ', [LAND_SIDE_CAP[v[0]], DEPTH_WORD[v[1]]], '、')))
            for i, r in enumerate(nxt):
                r.update({'level': lvl, 'who': who, 'order': i + 1})
            serve_next.extend(nxt)

            # ---- notes: each is written only when its numbers are there and say what the sentence says. On the page a
            # note is a headline, one measure and its bars: (value, label) or (value, label, 'lost') for the losing colour.
            # The sentence is there to open.
            notes = []
            note = lambda head, measure, bars, text, unit='pct': notes.append((head, measure, bars, text, unit))
            POINTS = W('Points won')
            big = lambda g, v: (g, v) in flow and flow[g, v]['n'] >= MIN_NOTE
            f = lambda g, v: flow[g, v]
            best = [r for r in types if r['n'] >= MIN_NOTE]
            if who == 'recv':
                if all(big('side', s) for s in SIDE_ORDER):
                    miss = [f('side', s)['miss'] for s in SIDE_ORDER]
                    bh, fh, mid = f('side', BH), f('side', FH), f('side', 'middle')
                    kw = dict(bh=p1(bh['pointRate']), mid=p1(mid['pointRate']), fh=p1(fh['pointRate']))
                    if max(miss) - min(miss) <= 8 and fh['early'] - bh['early'] >= 10:
                        note(T('Your return scores far more from the forehand side'), W('Won by the return'),
                             [(fh['early'], RECV_SIDE[FH]), (bh['early'], RECV_SIDE[BH])],
                             T('From the forehand side your return settles the point at once: it wins it {fh_early} of the time and '
                               'misses {fh_miss}. From the backhand side it misses about as often ({bh_miss}) but wins the point only '
                               '{bh_early} of the time{rallies}. Points won: {bh} from the backhand side, {mid} from the middle, {fh} '
                               'from the forehand side.',
                               fh_early=p1(fh['early']), fh_miss=p1(fh['miss']), bh_miss=p1(bh['miss']), bh_early=p1(bh['early']),
                               rallies=T(', and the rallies that follow go against you') if bh['next'] + bh['lostLater'] > bh['wonLater'] else '',
                               **kw))
                if big('depth', 'long') and big('depth', 'middle') and f('depth', 'long')['miss'] - f('depth', 'middle')['miss'] >= 5:
                    note(T('Long serves are the ones you miss'), W('Serves you miss'),
                         [(f('depth', 'long')['miss'], W('Long serves'), 'lost'), (f('depth', 'middle')['miss'], W('Serves to the middle third'), 'lost')],
                         T("Long serves are the ones you miss: {long} of them, against {half} of those bouncing in the middle third of "
                           "your half. {share} of the AI's serves are long.", long=p1(f('depth', 'long')['miss']),
                           half=p1(f('depth', 'middle')['miss']), share=p1(pc(f('depth', 'long')['n'], landed))))
                kinds_ = [k for k in SPIN_ORDER if big('spin', k)]
                if len(kinds_) >= 2:
                    lo_k = min(kinds_, key=lambda k: f('spin', k)['early'])
                    hi_k = max(kinds_, key=lambda k: f('spin', k)['early'])
                    if f('spin', hi_k)['early'] - f('spin', lo_k)['early'] >= 5:
                        note(T('Your return scores less against {kind}', kind=SPIN_WORD[lo_k]), W('Won by the return'),
                             [(f('spin', lo_k)['early'], T('{kind} serves', kind=SPIN_CAP[lo_k])),
                              (f('spin', hi_k)['early'], T('{kind} serves', kind=SPIN_CAP[hi_k]))],
                             T('Against its serves with {lo} your return wins the point only {lo_rate} of the time, against {hi_rate} '
                               'on its serves with {hi}.', lo=SPIN_WORD[lo_k], hi=SPIN_WORD[hi_k],
                               lo_rate=p1(f('spin', lo_k)['early']), hi_rate=p1(f('spin', hi_k)['early'])))
                dl, dh = ST[who, 'land-depth', 'long'], ST[who, 'land-depth', 'middle']
                if dl['n'] >= MIN_NOTE and dh['n'] >= MIN_NOTE and dl['won'] / dl['n'] - dh['won'] / dh['n'] >= 0.05:
                    note(T('A long return wins more points'), POINTS,
                         [(pc(dl['won'], dl['n']), W('Return lands long')), (pc(dh['won'], dh['n']), W('Return lands in the middle third'))],
                         T('A return that lands long wins you {long} of points, one in the middle third of the half {half}.',
                           long=p1(pc(dl['won'], dl['n'])), half=p1(pc(dh['won'], dh['n']))))
                if tot['untouched'] and pc(tot['untouched'], tot['n']) >= 2:
                    note(T('Serves you did not touch'), W("Share of the AI's serves"),
                         [(pc(tot['untouched'], tot['n']), T('{n} serves', n=f"{tot['untouched']:,}"), 'lost')],
                         T('On {share} of its serves ({n}) you did not get a bat on the ball.',
                           share=p1(pc(tot['untouched'], tot['n'])), n=f"{tot['untouched']:,}"))
                if len(best) >= 2:
                    note(T('Hardest and easiest serve to face'), POINTS,
                         [(best[-1]['pointRate'], rbi(best[-1], 'label')), (best[0]['pointRate'], rbi(best[0], 'label'))],
                         T('Hardest serve to face: {hard}, {hard_rate} of points won over {hard_n} serves. Easiest: {easy}, {easy_rate} '
                           'over {easy_n}.', hard=lower(rbi(best[-1], 'label')), hard_rate=p1(best[-1]['pointRate']),
                           hard_n=f"{best[-1]['n']:,}", easy=lower(rbi(best[0], 'label')), easy_rate=p1(best[0]['pointRate']),
                           easy_n=f"{best[0]['n']:,}"))
            else:
                a = f('all', 'all')
                if a['next'] + a['early'] >= 40:
                    note(T('The third ball decides most points'), W('Share of your service points'),
                         [(a['next'], W('Lost on your third ball'), 'lost'), (a['early'], W('Won by the serve or the third ball'))],
                         T('On your serve the third ball decides most points: you lose {next} of your service points on it and win '
                           '{early} with it or with the serve itself. Your serve misses {miss} of the time.',
                           next=p1(a['next']), early=p1(a['early']), miss=p1(a['miss'])))
                lo, hi = ST[who, 'pace', 0], ST[who, 'pace', len(bands) - 1]
                if lo['third'] >= MIN_NOTE and hi['third'] >= MIN_NOTE and lo['thirdOk'] / lo['third'] - hi['thirdOk'] / hi['third'] >= 0.1:
                    note(T('A slow return sets up your third ball'), W('Third balls landed'),
                         [(pc(lo['thirdOk'], lo['third']), T('Return under {v} m/s', v=bands[0][1])),
                          (pc(hi['thirdOk'], hi['third']), T('Return at {v} m/s or more', v=bands[-1][0]))],
                         T("The pace of the AI's return sets up your third ball. When the return comes at under {slow} m/s you land "
                           '{lo_land} of third balls and win {lo_won} of points; at {fast} m/s or more, {hi_land} and {hi_won}.',
                           slow=bands[0][1], fast=bands[-1][0], lo_land=p1(pc(lo['thirdOk'], lo['third'])), lo_won=p1(pc(lo['won'], lo['n'])),
                           hi_land=p1(pc(hi['thirdOk'], hi['third'])), hi_won=p1(pc(hi['won'], hi['n']))))
                zs = sorted(((c['won'] / c['n'], v, c) for (w, g, v), c in ST.items() if w == who and g == 'zone' and c['n'] >= MIN_NOTE), key=lambda t: t[0])
                if len(zs) >= 2 and zs[-1][0] - zs[0][0] >= 0.1:
                    (_, wv, wc), (_, bv, bc) = zs[0], zs[-1]
                    note(T("Where the AI's return lands decides a lot"), POINTS,
                         [(pc(wc['won'], wc['n']), join(', ', [LAND_SIDE_CAP[wv[0]], DEPTH_WORD[wv[1]]], '、')),
                          (pc(bc['won'], bc['n']), join(', ', [LAND_SIDE_CAP[bv[0]], DEPTH_WORD[bv[1]]], '、'))],
                         T("Where the AI's return lands decides a lot: {worst}, and you win {worst_rate} of points ({worst_n} returns); "
                           '{best}, and you win {best_rate} ({best_n}).',
                           worst=join(', ', [LAND_SIDE[wv[0]], DEPTH_WORD[wv[1]]], '、'), worst_rate=p1(pc(wc['won'], wc['n'])),
                           worst_n=f"{wc['n']:,}", best=join(', ', [LAND_SIDE[bv[0]], DEPTH_WORD[bv[1]]], '、'),
                           best_rate=p1(pc(bc['won'], bc['n'])), best_n=f"{bc['n']:,}"))
                if big('depth', 'long') and big('depth', 'middle') and f('depth', 'long')['returnSpeed'] - f('depth', 'middle')['returnSpeed'] >= 0.5:
                    note(T('Your long serves come back faster'), W("Speed of the AI's return, m/s"),
                         [(f('depth', 'long')['returnSpeed'], W('After a long serve')), (f('depth', 'middle')['returnSpeed'], W('After a serve to the middle third'))],
                         T('Your long serves come back faster: {long} m/s on average, against {half} for those to the middle third. '
                           'You land {long_land} of third balls after a long serve and {half_land} after one to the middle third.',
                           long=f('depth', 'long')['returnSpeed'], half=f('depth', 'middle')['returnSpeed'],
                           long_land=p1(f('depth', 'long')['thirdLanded']), half_land=p1(f('depth', 'middle')['thirdLanded'])),
                         unit='ms')
                kinds_ = [k for k in SPIN_ORDER if big('spin', k)]
                if len(kinds_) >= 2:
                    hi_k = max(kinds_, key=lambda k: f('spin', k)['pointRate'])
                    lo_k = min(kinds_, key=lambda k: f('spin', k)['pointRate'])
                    top, little = f('spin', hi_k)['pointRate'], f('spin', lo_k)['pointRate']
                    if top - little >= 3:
                        note(T('{kind} serves win more points', kind=SPIN_CAP[hi_k]), POINTS,
                             [(top, T('{kind} serves', kind=SPIN_CAP[hi_k])), (little, T('{kind} serves', kind=SPIN_CAP[lo_k]))],
                             T('Serves with {hi} win {top} of points, serves with {lo} {little}.', hi=SPIN_WORD[hi_k],
                               lo=SPIN_WORD[lo_k], top=p1(top), little=p1(little)))
                rare = [s for s in SIDE_ORDER if ST[who, 'side', s]['n'] < 0.05 * landed]
                if rare and landed >= 200:
                    note(T('You rarely serve {where}', where=bilist([SERVE_SIDE_LOW[s] for s in rare])), W('Share of your serves'),
                         [(pc(ST[who, 'side', s]['n'], landed), SERVE_SIDE[s]) for s in rare],
                         join(' ', [T('You have served {where} only {n} times in {total}.', where=SERVE_SIDE_LOW[s],
                                      n=f"{ST[who, 'side', s]['n']:,}", total=f'{landed:,}') for s in rare], ''))
                if len(best) >= 2:
                    note(T('Best and weakest serve'), POINTS,
                         [(best[0]['pointRate'], rbi(best[0], 'label')), (best[-1]['pointRate'], rbi(best[-1], 'label'))],
                         T('Best serve: {best}, {best_rate} of points won over {best_n} serves. Weakest: {worst}, {worst_rate} over '
                           '{worst_n}.', best=lower(rbi(best[0], 'label')), best_rate=p1(best[0]['pointRate']),
                           best_n=f"{best[0]['n']:,}", worst=lower(rbi(best[-1], 'label')), worst_rate=p1(best[-1]['pointRate']),
                           worst_n=f"{best[-1]['n']:,}"))
            for i, (head, measure, bars, text, unit) in enumerate(notes):
                row = {'key': f'{lvl}|{who}|{i + 1}', 'level': lvl, 'who': who, 'rank': i + 1, 'unit': unit, 'bars': len(bars)}
                put(row, 'head', head)
                put(row, 'measure', measure)
                put(row, 'text', text)
                for j, (v, label, *tone) in enumerate(bars):
                    row[f'bar{j + 1}'] = v
                    put(row, f'bar{j + 1}_label', label)
                    if tone:
                        row[f'bar{j + 1}_tone'] = tone[0]
                serve_notes.append(row)
    write('serve_flow', serve_flow)
    write('serve_types', serve_types)
    write('serve_next', serve_next)
    write('serve_notes', serve_notes)

    days = []
    for d in sorted(day_items):
        rows = [r for r, _, _ in day_items[d]]
        lv = sorted({r['level'] for r in rows})
        days.append({'key': d, 'date': d, 'level': lv[-1], 'levels': ' / '.join(map(str, lv)), 'matches': len(rows),
                     'wins': sum(r['result'] == 'Won' for r in rows), 'games': sum(r['gamesWon'] + r['gamesLost'] for r in rows),
                     'gamesWon': sum(r['gamesWon'] for r in rows),
                     'gameRate': pc(sum(r['gamesWon'] for r in rows), sum(r['gamesWon'] + r['gamesLost'] for r in rows)),
                     **agg([(y, p) for _, y, pts in day_items[d] for p in pts])})
    write('days', days)

    levels, insights, zones, wvl = [], [], [], []
    for lvl in sorted(level_items):
        items = level_items[lvl]
        ms = [r for r in scope_ms if r['level'] == lvl]
        # each point counted from your side of the table in its own match (you can play from side A or side B)
        s_you, s_ai = Counter(), Counter()
        for y, p in items:
            s_you.update(metric_sums([p], y))
            s_ai.update(metric_sums([p], 'B' if y == 'A' else 'A'))
        pm_you = {k: from_sums(s_you, k) for k in METRICS}
        pm_ai = {k: from_sums(s_ai, k) for k in METRICS}
        row = {'key': lvl, 'level': lvl, 'from': ms[0]['date'], 'to': ms[-1]['date'], 'matches': len(ms), **agg(items)}
        for k in METRICS:
            row['you_' + k] = r1(pm_you[k]); row['ai_' + k] = r1(pm_ai[k])
        levels.append(row)
        shot_mix.extend(mix_rows(f'L{lvl}', items))

        def ins(topic, item, n, k=None, k2=None, total=None):
            insights.append({'key': f'{lvl}|{topic}|{item}', 'level': lvl, 'topic': topic, 'item': item, 'n': n,
                             'share': pc(n, total) if total else None, 'k': k, 'rate': pc(k, n) if k is not None else None,
                             'k2': k2, 'rate2': pc(k2, n) if k2 is not None else None})

        lost = [(y, p) for y, p in items if p['winner'] != y]
        won = [(y, p) for y, p in items if p['winner'] == y]
        lc, wc = Counter(), Counter()
        for y, p in lost:
            h = p['hits']
            if h and h[-1]['side'] == y and not h[-1]['ok']:
                lc['serveMiss' if h[-1]['serve'] else 'returnMiss' if h[-1]['n'] == 2 else 'rallyMiss'] += 1
            elif h and h[-1]['side'] != y and h[-1]['ok']:
                lc['aiAce' if h[-1]['serve'] else 'aiWinner'] += 1
            else:
                lc['other'] += 1
        for y, p in won:
            h = p['hits']
            if h and h[-1]['side'] == y and h[-1]['ok']:
                wc['ace' if h[-1]['serve'] else 'winner'] += 1
            elif h and h[-1]['side'] != y and not h[-1]['ok']:
                wc['aiServeMiss' if h[-1]['serve'] else 'aiReturnMiss' if h[-1]['n'] == 2 else 'aiMiss'] += 1
            else:
                wc['other'] += 1
        for k in ('rallyMiss', 'returnMiss', 'serveMiss', 'aiWinner', 'aiAce', 'other'):
            ins('lost', k, lc[k], total=len(lost))
        ins('lost', 'yourMisses', lc['rallyMiss'] + lc['returnMiss'] + lc['serveMiss'], total=len(lost))
        ins('lost', 'aiOutright', lc['aiWinner'] + lc['aiAce'], total=len(lost))
        for k in ('winner', 'aiMiss', 'aiReturnMiss', 'aiServeMiss', 'ace', 'other'):
            ins('won', k, wc[k], total=len(won))
        for name, lo, hi in [('1', 1, 1), ('2', 2, 2), ('3', 3, 3), ('4', 4, 4), ('5-6', 5, 6), ('7-9', 7, 9), ('10+', 10, 999)]:
            xs = [p['winner'] == y for y, p in items if lo <= len(p['hits']) <= hi]
            ins('rally', name, len(xs), sum(xs), total=len(items))
        ins('rally', '1-2', sum(1 for y, p in items if 1 <= len(p['hits']) <= 2),
            sum(1 for y, p in items if 1 <= len(p['hits']) <= 2 and p['winner'] == y), total=len(items))
        ins('rally', '3+', sum(1 for y, p in items if len(p['hits']) >= 3),
            sum(1 for y, p in items if len(p['hits']) >= 3 and p['winner'] == y), total=len(items))
        for who in ('you', 'ai'):
            acc = defaultdict(lambda: [0, 0, 0])      # n, landed (or your return landed), you won
            for y, p in items:
                h = p['hits']
                if not h or (h[0]['side'] == y) != (who == 'you'):
                    continue
                a = acc[spin_kind(h[0])]
                if who == 'you':
                    a[0] += 1; a[1] += h[0]['ok']; a[2] += p['winner'] == y
                elif h[0]['ok']:                       # AI serves that landed: how your return did
                    a[0] += 1; a[1] += len(h) >= 2 and h[1]['ok']; a[2] += p['winner'] == y
            tot = sum(a[0] for a in acc.values())
            for kind in (names.KIND_NAME[c] for c in reversed(names.KINDS)):
                if kind in acc:
                    a = acc[kind]
                    ins(who + 'Serve', kind, a[0], a[2], a[1], total=tot)
        # serve zones, your view; youWon from your side
        zacc = defaultdict(lambda: [0, 0])
        for y, p in items:
            h = p['hits']
            if not h or not h[0]['ok']:
                continue
            rb = next((b for b in p['bounces'] if b['side'] != h[0]['side']), None)
            if not rb:
                continue
            server = 'You' if h[0]['side'] == y else 'AI'
            sx = 1 if y == 'A' else -1
            col, dep = zone(rb['pos'][0] * sx, rb['pos'][2] * sx)
            for c, d in ((col, dep), (col, 'all'), ('all', dep), ('all', 'all')):
                z = zacc[(server, c, d)]; z[0] += 1; z[1] += p['winner'] == y
        for (server, c, d), (n, w) in sorted(zacc.items()):
            zones.append({'key': f'{lvl}|{server}|{c}|{d}', 'level': lvl, 'server': server, 'col': c, 'depth': d,
                          'serves': n, 'youWon': w, 'youWonRate': pc(w, n)})
        for res in ('Won', 'Lost'):
            its = [(y, p) for d in day_items.values() for (r, y, pts) in d if r['level'] == lvl and r['result'] == res for p in pts]
            if its:
                wvl.append({'key': f'{lvl}|{res}', 'level': lvl, 'result': res,
                            'matches': sum(1 for r in ms if r['result'] == res), **agg(its)})

    # ---------------- shot explorer: the kinds of ball that cost you most ----------------
    # At the plan's level, your returns are grouped by the serve (side, spin, depth) and your rally shots by the ball that
    # came: chops and pushes (any backspin off the bat) as one kind, every other ball by spin kind, side, fast or slower;
    # returns and those balls also by the way the ball's sidespin curves it, if it has any
    # (kinds.py; the names are names.py's). A try is a ball you
    # hit or one that landed untouched; it fails when you miss it or never reach it. A group's cost is how many more of
    # its balls fail in a match than would in your other balls of the same role that came at the same speeds (kinds.finder). Two scopes: recent (every match at
    # that level from the plan's recent sessions on) and all.
    assert FAST == PACE
    TOP_GROUPS = 8
    SIDE_TO = {'B': W('to your backhand side'), 'M': W('into the middle'), 'F': W('to your forehand side')}
    PACE_WORD = {'f': W('fast'), 's': W('slower')}
    CURVE_TO = {'bB': W('sidespin curving toward your backhand side'), 'fF': W('sidespin curving toward your forehand side')}
    C_SPIN = names.KIND_NAME
    C_DEPTH = {v: k for k, v in names.DEPTH_LETTER.items()}
    shot_groups = []
    recent_from = plan[0]['recentFrom']
    for scope, ms in (('recent', [r for r in lv_ms if r['date'] >= recent_from]), ('all', lv_ms)):
        found = [w for w in ball_kinds.finder((r for m in ms for r in shot_items.get(m['key'], [])), len(ms)) if w.extra > 0]
        for i, w in enumerate(found[:TOP_GROUPS]):
            role, came, spin, side, depth, pace, curve = w.kind
            # 'usual' is the yardstick: the failure rate of your other balls of the same role that came at the same speeds
            row = {'key': f'{scope}|{i + 1}', 'id': w.key, 'scope': scope, 'rank': i + 1, 'level': plan_level, 'matches': len(ms),
                   'from': recent_from if scope == 'recent' else None, 'role': role, 'came': came, 'spin': spin, 'side': side,
                   'depth': depth, 'pace': pace, 'curve': curve, 'n': w.n, 'failed': w.failed, 'rate': pc(w.failed, w.n),
                   'usual': r1(100 * w.yardstick), 'extra': round(w.extra, 2), 'z': r1(w.z), 'clear': w.clear,
                   'balls': w.balls, 'ballsFailed': w.balls_failed, **w.miss}
            kind_of = type_label('recv', {'B': BH, 'M': 'middle', 'F': FH}[side], C_SPIN[spin], C_DEPTH[depth]) if role == 'R' else None
            put(row, 'label', T('Returns of serves: {type}', type=lower(join(', ', [kind_of, CURVE_TO[curve]], '、') if curve in CURVE_TO else kind_of))
                if role == 'R' else T('Rally shots against {spin} (chops and pushes)', spin=SPIN_WORD[C_SPIN[spin]]) if came
                else T('Rally shots against {pace} {spin} {side}, with {curve}', pace=PACE_WORD[pace], spin=SPIN_WORD[C_SPIN[spin]],
                       side=SIDE_TO[side], curve=CURVE_TO[curve]) if curve in CURVE_TO
                else T('Rally shots against {pace} {spin} {side}', pace=PACE_WORD[pace], spin=SPIN_WORD[C_SPIN[spin]],
                       side=SIDE_TO[side]))
            shot_groups.append(row)
    write('shot_groups', shot_groups)


    # ---------------- findings: what decides your points at your main level ----------------
    # The six findings at the top of the page. Each headline is picked by a fixed rule from the numbers in its text, so it
    # holds for any player and changes when the numbers do. A finding without enough matches or shots behind it is left
    # out. The main level is the training plan's: the AI level with the most points in your last five sessions.
    LEVEL_WORDS = {100: (W('legendary'), W('Legendary'))}
    FIND_GAP = 5            # percentage points between two rates before a headline calls one better
    FIND_LAND_GAP = 3       # the same for landing rates, which rest on thousands of shots
    FIND_PACE_GAP = 0.5     # m/s of rally speed
    FIND_MIN = 30           # fewest serves behind a serve comparison
    FIND_MIN_SHOTS = 50     # fewest shots of a type behind a shot comparison
    FIND_BAND = 10          # fewest shots in a speed band for that band's rate to stand for the speed (the sidespin finding)
    FIND_MIN_MATCHES = 3    # fewest matches won (and lost) behind the won-versus-lost finding
    FIND_MIN_POINTS = 100   # fewest points at the level behind any finding (a single match is too few to say anything)
    SHOT_ONE = {'Drive': W('drive'), 'Loop': W('loop'), 'Push': W('push'), 'Chop': W('chop')}
    SHOT_MANY = {'Drive': W('drives'), 'Loop': W('loops'), 'Push': W('pushes'), 'Chop': W('chops')}
    SERVE_SUBJECT = {k: T('Your {kind} serves', kind=SPIN_WORD[k]) for k in SPIN_WORD}
    SERVE_ADJ = dict(SPIN_WORD)
    AI_SERVES = {k: T('its {kind} serves', kind=SPIN_WORD[k]) for k in SPIN_WORD}
    cap = lambda b: b.map(lambda s: s[:1].upper() + s[1:], lambda s: s)


    def level_words(lv):
        name, title = LEVEL_WORDS.get(lv, (None, None))
        row = {}
        if PEOPLE:
            return put(put(put(row, 'levelName', W('online matches')), 'levelTitle', W('Online')), 'levelText', W('online matches'))
        put(row, 'levelName', name or T('level {lv}', lv=lv))
        put(row, 'levelTitle', title or T('Level {lv}', lv=lv))
        put(row, 'levelText', T('{name} (level {lv})', name=name, lv=lv) if name else T('level {lv}', lv=lv))
        return row


    def bold(v, fmt=p1):
        return f'**{fmt(v)}**' if v is not None else '**—**'


    def findings_rows(L):
        keyed = lambda rows: {str(r['key']): r for r in rows}
        I, Wv, LV, Z, S = keyed(insights), keyed(wvl), keyed(levels), keyed(zones), keyed(shot_mix)
        g = lambda d, k, f: (d.get(k) or {}).get(f)
        out = []
        if (g(I, f'{L}|rally|1-2', 'n') or 0) + (g(I, f'{L}|rally|3+', 'n') or 0) < FIND_MIN_POINTS:
            return out

        # Bars go in flat columns (bar1, bar1_label, bar1_tone, bar2 ...; `bars` is how many): a dashboard host hands a
        # nested list in a row to the page as JSON text, so rows hold plain values only.
        # flat: the finding finds no clear difference ("about the same"); it goes last and the page shows its headline alone
        def add(key, title, text, bars, flat=False):
            row = put(put({'key': key, 'rank': len(out) + 1, 'level': L, 'flat': int(flat)}, 'title', title), 'text', text)
            n = 0
            for a, v, t in bars:
                if v is not None:
                    n += 1
                    row[f'bar{n}'] = v
                    row[f'bar{n}_tone'] = t
                    put(row, f'bar{n}_label', a)
            row['bars'] = n
            out.append(row)

        # how the points you lose end
        miss, ai_out = g(I, f'{L}|lost|yourMisses', 'share'), g(I, f'{L}|lost|aiOutright', 'share')
        if miss is not None and ai_out is not None:
            title = (W('Most lost points are your own misses') if miss >= 50 else
                     W("Most lost points are the AI's winners") if ai_out >= 50 else
                     W("Your misses and the AI's winners split your lost points"))
            add('misses', title,
                T("Of the points you lose, {miss} end with your shot missing: rally shots {rally}, returns {ret}, serves {serve}. "
                  "The AI wins {ai} with a shot you can't get back.",
                  miss=bold(miss), rally=bold(g(I, f'{L}|lost|rallyMiss', 'share')), ret=bold(g(I, f'{L}|lost|returnMiss', 'share')),
                  serve=bold(g(I, f'{L}|lost|serveMiss', 'share')), ai=bold(ai_out)),
                [(W('Lost to your own miss'), miss, 'you'), (W('Lost to an AI winner'), ai_out, 'ai')])

        # matches won against matches lost: landing the ball, and pace
        w, l = Wv.get(f'{L}|Won'), Wv.get(f'{L}|Lost')
        if (w and l and w['matches'] >= FIND_MIN_MATCHES and l['matches'] >= FIND_MIN_MATCHES
                and None not in (w['rallyLanded'], l['rallyLanded'], w['rallySpeed'], l['rallySpeed'])):
            dl, ds = w['rallyLanded'] - l['rallyLanded'], w['rallySpeed'] - l['rallySpeed']
            land, pace = dl >= FIND_LAND_GAP, abs(ds) >= FIND_PACE_GAP
            title = (W('Landing the ball wins matches, not speed') if land and not pace else
                     W('In matches you win, you land more and hit harder') if land and ds > 0 else
                     W('In matches you win, you land more and hit softer') if land else
                     W('Pace, more than landing, sets your wins apart') if pace and ds > 0 else
                     W('You hit softer in the matches you win') if pace else
                     W('Your wins and losses look alike on landing and pace'))
            add('landing', title,
                T('In matches you won, {w_rally} of your rally shots and {w_ret} of your returns landed. In matches you lost: {l_rally} '
                  'and {l_ret}. Your rally speed was {w_speed} m/s in matches won and {l_speed} m/s in matches lost.',
                  w_rally=bold(w['rallyLanded']), w_ret=bold(w['returnsLanded']), l_rally=bold(l['rallyLanded']),
                  l_ret=bold(l['returnsLanded']), w_speed=bold(w['rallySpeed'], ER1), l_speed=bold(l['rallySpeed'], ER1)),
                [(W('Rally shots landed, matches won'), w['rallyLanded'], 'you'), (W('Rally shots landed, matches lost'), l['rallyLanded'], 'ai')],
                flat=not (land or pace))

        # the return
        lv = LV.get(str(L))
        if lv and lv.get('you_returnSuccess') is not None and lv.get('ai_returnSuccess') is not None:
            yr, ar = lv['you_returnSuccess'], lv['ai_returnSuccess']
            own = [lv.get('servesLanded'), lv.get('returnsLanded'), lv.get('rallyLanded')]
            weakest = None not in own and own[1] <= min(own[0], own[2])
            title = ((W('The return is your weakest shot') if weakest else W('The AI returns better than you do')) if yr <= ar - FIND_GAP else
                     W('You return better than the AI does') if yr >= ar + FIND_GAP else W('You return about as well as the AI'))
            text = T('You land {you} of returns; the AI lands {ai}.', you=bold(yr), ai=bold(ar))
            bh, fh = Z.get(f'{L}|AI|{BH}|all'), Z.get(f'{L}|AI|{FH}|all')
            if bh and fh and bh['serves'] >= FIND_MIN and fh['serves'] >= FIND_MIN:
                text += T(' When its serve lands on your backhand side ({where}) you win {bh} of points, on your forehand side {fh}.',
                          where=LAND_SIDE[BH], bh=bold(bh['youWonRate']), fh=bold(fh['youWonRate']))
            spins = [(k, I[f'{L}|aiServe|{k}']) for k in SPIN_ORDER
                     if f'{L}|aiServe|{k}' in I and I[f'{L}|aiServe|{k}']['n'] >= FIND_MIN and I[f'{L}|aiServe|{k}']['rate'] is not None]
            if len(spins) >= 2:
                parts = [T('{rate} of points against {what}' if i == 0 else '{rate} against {what}', rate=bold(r['rate']), what=AI_SERVES[k])
                         for i, (k, r) in enumerate(spins)]
                text += T(' You win {parts}.', parts=bilist(parts, '，'))
            add('return', title, text, [(W('Your returns that land'), yr, 'you'), (W("The AI's returns that land"), ar, 'ai')],
                flat=ar - FIND_GAP < yr < ar + FIND_GAP)

        # short points against rallies
        r12, r3 = g(I, f'{L}|rally|1-2', 'rate'), g(I, f'{L}|rally|3+', 'rate')
        if (r12 is not None and r3 is not None and g(I, f'{L}|rally|1-2', 'n') >= FIND_MIN
                and g(I, f'{L}|rally|3+', 'n') >= FIND_MIN):
            d = r3 - r12
            title = ((W("You're stronger once a rally starts") if r3 >= 55 else
                      W("Past the first two shots you're close to even") if r3 >= 45 else
                      W('You do better once a rally starts')) if d >= FIND_GAP else
                     W('The first two shots are your better chance') if d <= -FIND_GAP else
                     W('Short points and rallies go about the same for you'))
            add('rally', title,
                T('Points that end on the serve or the return give you {short}. Once a point reaches a third shot, you win {long} of them.',
                  short=bold(r12), long=bold(r3)),
                [(W('Won when it ends by shot 2'), r12, 'you'), (W('Won when it reaches shot 3'), r3, 'you')], flat=-FIND_GAP < d < FIND_GAP)

        # your serve: spin and depth
        kinds = [(k, I[f'{L}|youServe|{k}']) for k in SPIN_ORDER
                 if f'{L}|youServe|{k}' in I and I[f'{L}|youServe|{k}']['n'] >= FIND_MIN and I[f'{L}|youServe|{k}']['rate'] is not None]
        # depth: short serves (first bounce in the third of the half nearest the net) against all your other serves that landed
        short, every = Z.get(f'{L}|You|all|short'), Z.get(f'{L}|You|all|all')
        depth, rest = None, None
        if short and every and short['serves'] >= FIND_MIN and every['serves'] - short['serves'] >= FIND_MIN:
            rest = pc(every['youWon'] - short['youWon'], every['serves'] - short['serves'])
            if short['youWonRate'] <= rest - FIND_GAP:
                depth = 'short'
            elif short['youWonRate'] >= rest + FIND_GAP:
                depth = 'long'
        if kinds and (len(kinds) >= 2 or depth):
            used = max(kinds, key=lambda t: t[1]['n'])
            best = max(kinds, key=lambda t: t[1]['rate'])
            spin = None
            if best[0] != used[0] and best[1]['rate'] - used[1]['rate'] >= FIND_GAP:
                spin = T('Serve {kind} more often', kind=SPIN_WORD[best[0]])
            title = (T('{spin}, and not too short', spin=spin) if spin and depth == 'short' else
                     T('{spin}, and keep it short', spin=spin) if spin and depth == 'long' else
                     spin if spin else W('Your short serves win less than the rest') if depth == 'short' else
                     W('Your short serves win more than the rest') if depth == 'long' else
                     W('Your serves win about the same whatever the spin'))
            text = T('{share} of your serves carry {kind} and win {rate} of points.',
                     share=bold(used[1]['share']), kind=SPIN_WORD[used[0]], rate=bold(used[1]['rate']))
            for k, r in kinds:
                if k != used[0]:
                    text += T(' {what} win {rate}.', what=SERVE_SUBJECT[k], rate=bold(r['rate']))
            if rest is not None:
                text += T(' Serves that bounce in the third of the half nearest the net win {short} ({n} serves); the rest win {rest}.',
                          short=bold(short['youWonRate']), n=f"{short['serves']:,}", rest=bold(rest))
            if len(kinds) >= 2 and (spin or not depth):
                other = best if best[0] != used[0] else max((t for t in kinds if t[0] != used[0]), key=lambda t: t[1]['rate'])
                bars = [(T('Points won, {kind} serves', kind=SERVE_ADJ[other[0]]), other[1]['rate'], 'you'),
                        (T('Points won, {kind} serves', kind=SERVE_ADJ[used[0]]), used[1]['rate'], 'you')]
            else:
                bars = [(W('Points won, short serves'), short['youWonRate'], 'you'), (W('Points won, other serves'), rest, 'you')]
            add('serve', title, text, bars, flat=not (spin or depth))

        # rally shots by type
        mine = [S[f'L{L}|You|{s}'] for s in SHOT_ORDER if f'L{L}|You|{s}' in S and S[f'L{L}|You|{s}']['shots'] >= FIND_MIN_SHOTS]
        theirs = [S[f'L{L}|AI|{s}'] for s in SHOT_ORDER if f'L{L}|AI|{s}' in S and S[f'L{L}|AI|{s}']['shots'] >= FIND_MIN_SHOTS]
        if len(mine) >= 2:
            most = max(mine, key=lambda r: r['shots'])
            best = max(mine, key=lambda r: r['landed'] or 0)
            one, many = lambda r: SHOT_ONE[r['shot']], lambda r: SHOT_MANY[r['shot']]
            flat = best is not most and (best['landed'] or 0) - (most['landed'] or 0) < FIND_LAND_GAP
            if best is not most and (best['landed'] or 0) - (most['landed'] or 0) >= FIND_LAND_GAP:
                title = T('Your {best} lands more often than your {most}', best=one(best), most=one(most))
            elif best is most:
                title = T('Your {shot} is your most used and your surest shot', shot=one(most))
                best = max((r for r in mine if r is not most), key=lambda r: r['landed'] or 0)
            else:
                title = W('Your shots land about equally often, whatever the type')
            text = T('{most} are {share} of your rally shots and land {land} of the time. {best} land {best_land} and were your last '
                     'shot in {wins} points you won.', most=cap(many(most)), share=bold(most['share']), land=bold(most['landed']),
                     best=cap(many(best)), best_land=bold(best['landed']), wins=bold(best['winners'], INT))
            if theirs:
                t = max(theirs, key=lambda r: r['shots'])
                text += T(" The AI's most used shot is the {shot}: {share} of its rally shots, and it lands {land}.",
                          shot=one(t), share=bold(t['share']), land=bold(t['landed']))
            add('shots', title, text,
                [(T('Your {shots} that land', shots=many(best)), best['landed'], 'you'),
                 (T('Your {shots} that land', shots=many(most)), most['landed'], 'you')], flat=flat)

        # your rally shots with heavy sidespin (names.curve, by how far it bends the ball) against those with light or none,
        # hit at the same speeds (kinds.at_same_speeds): the two may differ in speed, and speed changes how often a shot
        # lands. The headline says the heavy ones land less (or more) often when the gap is FIND_LAND_GAP points or more
        # and a gap that large turns up by chance about one time in ten or less (MIN_Z); else it finds no clear
        # difference. It says nothing of why: the logs carry the ball, not the swing.
        mine = [(names.band(r['speed'] / 10, names.SPEED_EDGES), r['ok'], r['miss'] == 'w', r['sk'] in 'LR')
                for m in scope_ms if m['level'] == L for r in shot_items.get(m['key'], [])
                if r['role'] == 'A' and r.get('sk') in ('l', 'L', 'r', 'R', 'n')]
        c = ball_kinds.at_same_speeds([t[:3] for t in mine if t[3]], [t[:3] for t in mine if not t[3]],
                                      FIND_BAND, FIND_MIN_SHOTS, FIND_LAND_GAP, MIN_Z)
        if c:
            title = (W('Your shots with heavy sidespin land less often') if c['clear'] < 0 else
                     W('Your shots with heavy sidespin land more often') if c['clear'] > 0 else
                     W('Sidespin makes no clear difference to how often you land'))
            add('sidespin', title,
                T('{heavy} of your rally shots with heavy sidespin landed ({n} shots), and {heavy_wide} went wide. Your shots with '
                  'light or no sidespin, hit at the same speeds, landed {other} and went wide {other_wide}.',
                  heavy=bold(r1(c['landed'])), n=f"{c['n']:,}", heavy_wide=bold(r1(c['wide'])), other=bold(r1(c['other_landed'])),
                  other_wide=bold(r1(c['other_wide']))),
                [(W('Heavy sidespin: landed'), r1(c['landed']), 'you'), (W('Light or none, same speeds: landed'), r1(c['other_landed']), 'you')],
                flat=not c['clear'])
            # how many shots it compared, and how many there were: the page opens them in Find shots only when it is all of them
            out[-1].update(n=c['n'], nAll=sum(1 for t in mine if t[3]))
        out.sort(key=lambda r: r['flat'])
        for i, r in enumerate(out):
            r['rank'] = i + 1
        return out


    ER1 = lambda v: f'{v:.1f}'
    INT = lambda v: f'{v:,}'
    def shot_secs(rows):
        """How long a typical shot takes from one bat to the next, in seconds: the median gap between bat contacts over
        every replayed rally. The page's switches fade in over this time, so a change takes as long as a ball crossing."""
        gaps = []
        for r in rows:
            hs = [int(e.split(',')[4]) / 1000 for e in r['track'].split(';') if e.startswith('h,')]
            gaps += [b - a for a, b in zip(hs, hs[1:]) if 0.15 < b - a < 2.5]
        if not gaps:
            return None
        gaps.sort()
        n = len(gaps)
        return round(gaps[n // 2] if n % 2 else (gaps[n // 2 - 1] + gaps[n // 2]) / 2, 2)


    findings = []
    if level_items:
        main = plan_level if session_rows else max(level_items, key=lambda k: len(level_items[k]))
        ms_main = [r for r in scope_ms if r['level'] == main]
        findings.append({'key': 'main', 'rank': 0, 'level': main, 'matches': len(ms_main), 'hand': HAND, 'shotSecs': shot_secs(replay),
                         'from': ms_main[0]['date'] if ms_main else None, 'to': ms_main[-1]['date'] if ms_main else None,
                         **level_words(main)})
        findings += findings_rows(main)

    write('findings', findings)
    write('levels', levels)
    write('insights', insights)
    write('zones', zones)
    write('won_vs_lost', wvl)

    # ---------------- ratings: the online pass only ----------------
    # rating: one row for each rated match, in order: your rating before and after it, your opponent's, and the share of
    # such matches the ratings expect you to win. rating_bands: your results by how your opponent was rated against you,
    # beside what the ratings expected; a band is clearly above or below that (move) when a gap that large turns up by
    # chance about one time in ten (MIN_Z), each match counted as a separate try at its own expected share.
    # rating_notes: two or three sentences from the same numbers.
    RATING_GAP, RATING_MIN = 50, 5          # rating points that count as "about the same"; matches behind a sentence
    BANDS = [('lower', lambda: T('Rated {gap} or more below you', gap=RATING_GAP), lambda g: g <= -RATING_GAP),
             ('near', lambda: T('Within {gap} points of you', gap=RATING_GAP), lambda g: -RATING_GAP < g < RATING_GAP),
             ('higher', lambda: T('Rated {gap} or more above you', gap=RATING_GAP), lambda g: g >= RATING_GAP),
             ('all', lambda: W('Every rated opponent'), lambda g: True)]


    def band_row(key, label, ms, order):
        n, w = len(ms), sum(r['result'] == 'Won' for r in ms)
        exp = sum(r['rExp'] for r in ms) / 100
        var = sum(r['rExp'] / 100 * (1 - r['rExp'] / 100) for r in ms)
        z = (w - exp) / math.sqrt(var) if var else 0
        row = {'key': key, 'order': order, 'matches': n, 'wins': w, 'matchRate': pc(w, n), 'expWins': r1(exp), 'expRate': pc(exp, n),
               'diff': r1(w - exp), 'move': 0 if abs(z) < MIN_Z else 1 if z > 0 else -1,
               'opp': round(sum(r['rOpp'] for r in ms) / n), 'gap': round(sum(r['rOpp'] - r['rYou'] for r in ms) / n),
               **agg([(scope_items[r['key']][0], p) for r in ms for p in scope_items[r['key']][1]])}
        return put(row, 'label', label)


    if PEOPLE:
        rating = [{'key': r['key'], 'i': i + 1, 'date': r['date'], 'start': r['start'], 'session': r['session'], 'you': r['rYou'],
                   'after': after(r), 'opp': r['rOpp'], 'gap': r['rOpp'] - r['rYou'], 'ranked': r['ranked'], 'change': r['rChange'],
                   'exp': r['rExp'], 'won': int(r['result'] == 'Won'), 'score': f"{r['gamesWon']}–{r['gamesLost']}"}
                  for i, r in enumerate(rated)]
        rating_bands = []
        for order, (key, label, inside) in enumerate(BANDS):
            ms = [r for r in rated if inside(r['rOpp'] - r['rYou'])]
            if ms:
                rating_bands.append(band_row(key, label(), ms, order + 1))
        rating_notes = []
        if rated:
            s0 = summary[0]
            rating_notes.append(('good' if s0['ratingChange'] > 0 else 'bad' if s0['ratingChange'] < 0 else 'note',
                                 T('Your rating is {now}. It was {first} before your first rated match in the logs, {n} matches ago; '
                                   'since then it has been as high as {peak} and as low as {low}.' if len(rated) > 1 else
                                   'Your rating is {now}; it was {first} before your one rated match in the logs.',
                                   now=str(s0['rating']), first=str(s0['ratingFirst']), n=len(rated), peak=str(s0['ratingPeak']),
                                   low=str(s0['ratingLow']))))
            every = next(r for r in rating_bands if r['key'] == 'all')
            kw = dict(w=every['wins'], n=every['matches'], e=f"{every['expWins']:.1f}")
            if every['matches'] < RATING_MIN:
                rating_notes.append(('note', T('You have won {w} of {n} rated matches; the ratings expected {e}. That is too few '
                                               'matches to tell skill from luck.' if every['matches'] > 1 else
                                               'One rated match so far: too few to set your results against what the ratings expect.', **kw)))
            else:
                rating_notes.append(('good' if every['move'] > 0 else 'bad' if every['move'] < 0 else 'note',
                                     T('You have won {w} of {n} rated matches; the ratings expected {e}. That is clearly more than '
                                       'your rating says, so it should keep rising.' if every['move'] > 0 else
                                       'You have won {w} of {n} rated matches; the ratings expected {e}. That is clearly fewer than '
                                       'your rating says, so it may keep falling.' if every['move'] < 0 else
                                       'You have won {w} of {n} rated matches; the ratings expected {e}. That is within chance: you '
                                       'are playing at about your rating.', **kw)))
            lo, hi = (next((r for r in rating_bands if r['key'] == k), None) for k in ('lower', 'higher'))
            if lo and hi and lo['matches'] >= RATING_MIN and hi['matches'] >= RATING_MIN:
                rating_notes.append(('note', T('Against opponents rated {gap} or more below you, you win {lo} of matches and {lo_pts} '
                                               'of points; against those rated {gap} or more above you, {hi} and {hi_pts}.',
                                               gap=RATING_GAP, lo=p1(lo['matchRate']), lo_pts=p1(lo['pointRate']),
                                               hi=p1(hi['matchRate']), hi_pts=p1(hi['pointRate']))))
        write('rating', rating)
        write('rating_bands', rating_bands)
        write('rating_notes', [put({'key': str(i + 1), 'rank': i + 1, 'tone': tone}, 'text', text)
                               for i, (tone, text) in enumerate(rating_notes)])

# ---------------- the datasets that hold every match: written by the first pass only ----------------
if not PEOPLE:
    if other_ms:    # the online matches' shot mix as a whole, beside the mix at each AI level
        shot_mix.extend(mix_rows(f'L{H_LEVEL}', [(you, p) for m, you, _, pts in M if not m['ai'] for p in pts]))
    # every rule that names a ball, as names.py sets it: the page reads its numbers here instead of keeping copies
    # (a cell holds no list: the band edges go as text, "6,8,10,12,14")
    write('definitions', [dict(names.DEFS, key=f'v{names.VERSION}', **{k: ','.join(str(x) for x in names.DEFS[k])
                                                                       for k in ('speedEdges', 'timeEdges')})])
    write('shots', shots)
    write('matches', matches)
    write('match_sums', match_sums)
    write('shot_mix', shot_mix)
    write('serves', serves)
    write('points', points)
    # Point replays are the largest data by far and only one match is on screen at a time, so they are written one file a
    # month (replay_2026_11): the page asks for the month of the match it shows, a finished month never changes again, and
    # no single file keeps growing. A point's key starts with its match's date.
    replay_months = {}
    for r in replay:
        replay_months.setdefault('replay_' + r['key'][:7].replace('-', '_'), []).append(r)
    for name in sorted(replay_months):
        write(name, replay_months[name])
    for f in glob.glob(os.path.join(out_dir, 'replay*.json')):       # an earlier build's single file, or months that are gone
        if os.path.basename(f)[:-5] not in replay_months:
            os.remove(f)
    write('videos', [{'key': v['id'], 'kind': v['kind'], 'title': v['title'], 'url': v['url'], 'uploaded': v['at'],
                      'session': ms[0].get('session') if ms else v.get('session'), 'matches': len(ms),
                      'duration': round(v.get('duration') or 0)}
                     for v in VIDEOS for ms in [video_matches.get(v['id'], [])]])
i18n.set_voice(None)
