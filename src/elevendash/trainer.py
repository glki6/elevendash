"""The trainer on the bench: one tip after each game against the AI, from that game's points, and one for the match.

Eleven writes its log as you play, and File Sharing serves it as it grows, but only whole (it cannot send just the new
part), and the log grows at an even ~2.6 KB a second through a match, with nothing to tell a game's end by its size.
So the trainer reads the whole log (the same /getListing and /downloadFile the import uses) when a game could have
ended: after each read it knows the score, and the next read waits as long as the fewest points that could end the
game take (POINT seconds each, measured on real play: a point every 4 s or so, and the next game starts about a second
after the last one ends). Near game point that is every MIN_GAP seconds; at 0-0 it is half a minute.
When a game has just ended it works out one tip from that game's points: what cost you most of the points you lost
(serves, returns, slower or fast balls, hard shots, the AI's serves or winners), or that it was a clean game. When the
match is over it adds one more, the match's: the result, each game's score and what cost you most over the whole match.
The app's page shows them and reads out the match's (or each game's, or none: the player picks). Online matches get no
tips, and the log is read only once a minute then, so a match against a person is not slowed down. The log is held in
memory only and never written or sent anywhere.

How soon: Eleven writes its log to the headset about every 10 seconds, each time with lines some 12 seconds old
(measured 2026-12-01), so a game's end is in the file 12 to 22 seconds after it, and the next game has usually started
by then. Nothing on the computer can make that sooner. The player sets how often the trainer looks (every_of, the
trainer_every setting): the look at the list of logs and the least time between two reads of the whole log.
"""
import datetime
import re
import threading
import time
import urllib.error
import urllib.parse

from . import fetch, names
from .extract import extract_log

POLL = 3.0              # seconds between two looks at the Quest's list of logs, unless the player set how often
MIN_GROW = 2000         # bytes: less growth than this since the last read is the game logging our own requests
POINT = 3.0             # seconds: a quick point (the tenth fastest in a hundred, from real play)
MIN_GAP = 5.0           # seconds between two reads of the whole log, unless the player set more
EVERY = ('10', '5', '20', '30', '60')   # what the player may set (trainer_every), seconds; the first is the default
IDLE_GAP = 20.0         # ... while no match is being played
ONLINE_GAP = 60.0       # ... while the match in the log is against a person
TAIL = 400_000          # characters before the last match start that are read: its set-up lines are in them
PACE, HARD = names.FAST, names.HARD     # m/s: a fast ball, a hard shot (as on the dashboard)
NAME = re.compile(r'ALL-(\d\d)\.(\d\d)\.(\d{4})\.(\d{1,2})\.(\d\d)\.(\d\d)\.(AM|PM)\.log')
KEEP = 8                # tips kept for the page


def log_time(name):
    m = NAME.fullmatch(name)
    if not m:
        return None
    mo, d, y, h, mi, s, ap = m.groups()
    return datetime.datetime(int(y), int(mo), int(d), int(h) % 12 + (12 if ap == 'PM' else 0), int(mi), int(s))


START = '[matchRunning] from [False] to [True]'


def recent_matches(text, name='live.log', n=2):
    """The last n matches in a log's text (the last one being played or just over), read from a little before the
    first of them. Two, so a game that ended just before the next match started is still there to tell."""
    text = text[:text.rfind('\n') + 1]          # a log read while it is written can end halfway through a line
    i = len(text)
    for _ in range(n):
        j = text.rfind(START, 0, i)
        if j < 0:
            break
        i = j
    if i == len(text):
        return []
    start = 0 if i <= TAIL else text.rfind('\n', 0, i - TAIL) + 1
    head = ''
    if start:                   # the paddle hand is set when the game starts, long before: carry its line along
        j = text.rfind('"paddleHand":"', 0, start)
        if j >= 0:
            head = text[text.rfind('\n', 0, j) + 1:text.find('\n', j) + 1]
    return extract_log(name, head + text[start:])[-n:]


def latest_match(text, name='live.log'):
    """The last match in a log's text (being played or just over), or None."""
    found = recent_matches(text, name, 1)
    return found[-1] if found else None


def finished(game):
    a = sum(p.get('winner') == 'A' for p in game['points'])
    b = len(game['points']) - a
    return max(a, b) >= 11 and abs(a - b) >= 2


def points_to_end(m):
    """The fewest points that could end a game of match m from where it stands (11 when the last one is over)."""
    if not m['games'] or finished(m['games'][-1]):
        return 11
    pts = m['games'][-1]['points']
    a = sum(p.get('winner') == 'A' for p in pts)
    hi, lo = max(a, len(pts) - a), min(a, len(pts) - a)
    return max(1, max(11, lo + 2) - hi)


def _side(x, you, hand):
    """'bh' or 'fh' for a bounce at x on your side ('mid' in the middle), as you face the AI."""
    v = x * (1 if you == 'A' else -1)       # + is your right
    side = names.side_of(v)             # the thirds of the table's width, as the dashboard splits it
    if side == 'middle':
        return 'mid'
    right = side == 'right'
    return 'fh' if right == (hand != 'left') else 'bh'


def lost_how(p, you, hand):
    """How a point you lost was lost: serve, return (with the side), slow, fast, hard, ace, winner, or other."""
    hits = p.get('hits') or []
    if not hits:
        return 'other', None
    last = hits[-1]
    if last['side'] == you and not last['ok']:
        if last['serve']:
            return 'serve', None
        if last['n'] == 2:
            rb = next((b for b in p.get('bounces') or [] if b['side'] == you), None)
            return 'return', (_side(rb['pos'][0], you, hand) if rb else None)
        if last['speed'] >= HARD:
            return 'hard', None
        came = hits[-2]['speed'] if len(hits) >= 2 else 0
        return ('fast' if came >= PACE else 'slow'), None
    if last['side'] != you and last['ok']:
        return ('ace' if last['serve'] else 'winner'), None
    return 'other', None


ORDER = ('serve', 'return', 'slow', 'fast', 'hard', 'ace', 'winner')
# Two ways of saying each, taken in turn game by game, so the same advice twice running does not sound the same.
TIPS = {
    'serve': [('{n} serves missed. Next game, play a safe serve: land it first.',
               '發球失誤 {n} 次。下一局先發穩的球，先求發進。'),
              ('{n} serves missed. Slow the serve down and aim for the middle of the table.',
               '發球失誤 {n} 次。放慢發球，瞄準球桌中間。')],
    'return': [('{n} returns missed{side}. Read the spin as the AI serves, and just put the ball back deep.',
                '接發球失誤 {n} 次{side}。看清 AI 發球的旋轉，先求把球穩穩回深。'),
               ("{n} returns missed{side}. Stay low, watch the AI's bat as it serves, and send the ball back long.",
                '接發球失誤 {n} 次{side}。重心放低，看 AI 發球時的拍面，把球回長。')],
    'slow': [('{n} slower balls missed. Wait for them, and lift them onto the table before you add pace.',
              '較慢的球失誤 {n} 次。等球過來，先把球拉上桌，再加速。'),
             ('{n} slower balls missed. Let the ball come to you, and swing up through it.',
              '較慢的球失誤 {n} 次。讓球過來，由下往上揮拍擊球。')],
    'fast': [('{n} fast balls missed. Give yourself room: step back a little and block them back short.',
              '快球失誤 {n} 次。給自己多一點空間：稍微後退，把球擋短回去。'),
             ("{n} fast balls missed. Shorten your swing and use the AI's pace.",
              '快球失誤 {n} 次。縮小揮拍，借 AI 的球速回擊。')],
    'hard': [('{n} misses going for a hard shot. Hit the next ones at about eighty percent.',
              '強攻失誤 {n} 次。下一局用八成力。'),
             ('{n} misses going for a hard shot. Build the point first, then attack a ball that sits up.',
              '強攻失誤 {n} 次。先把球打穩，等到高球再進攻。')],
    'ace': [('{n} AI serves you could not touch. Stay low and ready, and move to the ball early.',
             'AI 發球直接得分 {n} 次。重心放低準備好，提早移動到球的位置。'),
            ('{n} AI serves you could not touch. Watch its bat, and get your feet moving before the bounce.',
             'AI 發球直接得分 {n} 次。看它的拍面，在球彈起前就移動腳步。')],
    'winner': [('The AI won {n} points with winners. Keep your ball low and deep so it cannot attack.',
                'AI 打出致勝球拿下 {n} 分。回球壓低、打深，讓它無法進攻。'),
               ('The AI won {n} points with winners. Move your ball around: go wide to its corners.',
                'AI 打出致勝球拿下 {n} 分。變換落點：打向它的兩個大角。')],
    'clean': [('Few mistakes this game. Keep it up.', '這局失誤很少，保持下去。'),
              ('A clean game. Same again.', '這局打得很乾淨，照這樣打。')],
}
SIDE = {'bh': (' on your backhand', '（反手位）'), 'fh': (' on your forehand', '（正手位）')}


def game_tip(m, gi, hand=None):
    """One tip for game gi (0-based, finished) of match m: {en, zh, game, you, ai, why, n}."""
    you = m['you']
    hand = hand if hand in ('right', 'left') else (m.get('hand') or 'right')
    pts = m['games'][gi]['points']
    mine = sum(p.get('winner') == you for p in pts)
    theirs = len(pts) - mine
    how = [lost_how(p, you, hand) for p in pts if p.get('winner') != you]
    counts = {k: sum(1 for w, _ in how if w == k) for k in ORDER}
    why = max(ORDER, key=lambda k: (counts[k], -ORDER.index(k)))
    if counts[why] < 2:
        why = 'clean'
    n = counts.get(why, 0)
    sides = [s for w, s in how if w == 'return' and s in SIDE]
    side = max(SIDE, key=sides.count) if why == 'return' and sides and max(sides.count(s) for s in SIDE) * 2 > n else None
    g = gi + 1
    games_you = sum(1 for x in m['games'][:g] if finished(x) and sum(p.get('winner') == you for p in x['points']) * 2 > len(x['points']))
    games_ai = sum(1 for x in m['games'][:g] if finished(x)) - games_you
    if mine > theirs:
        head = (f'Game {g} to you, {mine} to {theirs}.', f'第 {g} 局你贏，{mine} 比 {theirs}。')
    else:
        head = (f'Game {g} to the AI, {mine} to {theirs}.', f'第 {g} 局 AI 贏，{mine} 比 {theirs}。')
    over = bool(m.get('end')) and gi == len(m['games']) - 1
    if over:
        w = games_you > games_ai
        state = (f'Match over: {"you" if w else "the AI"} won {max(games_you, games_ai)} to {min(games_you, games_ai)}.',
                 f'比賽結束：{"你" if w else "AI"}以 {max(games_you, games_ai)} 比 {min(games_you, games_ai)} 獲勝。')
    else:
        state = (f'Games: you {games_you}, AI {games_ai}.', f'局數：你 {games_you}，AI {games_ai}。')
    en, zh = TIPS[why][gi % 2]
    s = SIDE.get(side, ('', ''))
    return {'kind': 'game', 'en': ' '.join((head[0], state[0], en.format(n=n, side=s[0]))),
            'zh': ''.join((head[1], state[1], zh.format(n=n, side=s[1]))),
            'game': g, 'you': mine, 'ai': theirs, 'why': why, 'n': n, 'over': over}


MATCH_CLEAN = ('Few mistakes in the whole match. Keep it up.', '整場比賽失誤很少，保持下去。')


def match_tip(m, hand=None):
    """One tip for the whole of match m (over): the result, each game's score, and what cost you most over the match
    (the second way of saying each, which never says "next game"). {kind: 'match', en, zh, you, ai, scores, why, n}."""
    you = m['you']
    hand = hand if hand in ('right', 'left') else (m.get('hand') or 'right')
    games = [g for g in m['games'] if g['points'] and finished(g)]
    scores = []
    for g in games:
        a = sum(p.get('winner') == you for p in g['points'])
        scores.append((a, len(g['points']) - a))
    won = sum(a > b for a, b in scores)
    lost = len(scores) - won
    how = [lost_how(p, you, hand) for g in games for p in g['points'] if p.get('winner') != you]
    counts = {k: sum(1 for w, _ in how if w == k) for k in ORDER}
    why = max(ORDER, key=lambda k: (counts[k], -ORDER.index(k)))
    if counts[why] < 2:
        why = 'clean'
    n = counts.get(why, 0)
    sides = [s for w, s in how if w == 'return' and s in SIDE]
    side = max(SIDE, key=sides.count) if why == 'return' and sides and max(sides.count(s) for s in SIDE) * 2 > n else None
    w = won > lost
    list_en = ', '.join(f'{a} to {b}' for a, b in scores)
    list_zh = '、'.join(f'{a} 比 {b}' for a, b in scores)
    head = (f'Match over: {"you" if w else "the AI"} won {max(won, lost)} to {min(won, lost)} ({list_en}).',
            f'比賽結束：{"你" if w else "AI"}以 {max(won, lost)} 比 {min(won, lost)} 獲勝（{list_zh}）。')
    en, zh = MATCH_CLEAN if why == 'clean' else TIPS[why][1]
    s = SIDE.get(side, ('', ''))
    return {'kind': 'match', 'en': ' '.join((head[0], en.format(n=n, side=s[0]))),
            'zh': ''.join((head[1], zh.format(n=n, side=s[1]))),
            'you': won, 'ai': lost, 'scores': scores, 'why': why, 'n': n, 'over': True}


class Trainer:
    """Watches the Quest's newest log while on, and keeps the tips for the page (view)."""

    def __init__(self, ws, host_of, hand_of=lambda: None, poll=POLL, every_of=None):
        self.ws, self.host_of, self.hand_of, self.poll, self.every_of = ws, host_of, hand_of, poll, every_of
        self.lock = threading.Lock()
        self.on = False
        self.state = 'off'          # off, starting, watching, online, no_match, unreachable
        self.tips = []              # {id, at, en, zh, ...}
        self.next_id = 1
        self.thread = None
        self.wake = threading.Event()
        self._reset()

    def _reset(self):
        self.name, self.read_size, self.next_at = None, -1, 0.0
        self.seen = None            # (match start, game number) already told; None until the first read
        self.told = set()           # matches whose own tip is told
        self.reads = 0

    def every(self):
        """How often the player set the trainer to look, in seconds, or None for the built-in pace."""
        try:
            v = float(self.every_of()) if self.every_of else 0.0
        except (TypeError, ValueError):
            return None
        return v if v > 0 else None

    def _keep(self, tip):
        with self.lock:
            tip.update(id=self.next_id, at=datetime.datetime.now().isoformat(timespec='seconds'))
            self.next_id += 1
            self.tips = (self.tips + [tip])[-KEEP:]
        return tip

    def view(self, since=0):
        with self.lock:
            return {'on': self.on, 'state': self.state, 'log': self.name or '', 'reads': self.reads,
                    'tips': [t for t in self.tips if t['id'] > since]}

    def set(self, on):
        """Switch the watch on or off. Switching it to the state it is already in (a second click, or a tab that had
        not seen another tab's switch yet) changes nothing. The view is read after the lock is let go: view() takes
        the same lock, which is not reentrant."""
        with self.lock:
            if on != self.on:
                self.on = on
                self.turn = getattr(self, 'turn', 0) + 1     # a watch from an earlier switch-on stops, even if still waiting
                if on:
                    self._reset()
                    self.tips = []
                    self.state = 'starting'
                    self.wake.clear()
                    self.thread = threading.Thread(target=self._loop, args=(self.turn,), daemon=True, name='elevendash-trainer')
                    self.thread.start()
                else:
                    self.state = 'off'
                    self.wake.set()
        return self.view()

    def _loop(self, turn=None):
        try:
            from .app import lower_build_thread
            lower_build_thread()
        except Exception:
            pass
        while True:
            with self.lock:
                if not self.on or (turn is not None and turn != self.turn):
                    return
            try:
                self.step()
            except fetch.QuestUnreachable:
                self._state('unreachable')
            except Exception as e:          # keep watching; say so on the page
                self._state('error:' + type(e).__name__)
            self.wake.wait(self.every() or self.poll)
            self.wake.clear()           # woken early (switched off, or the setting changed): the next wait is a full one

    def _state(self, s):
        with self.lock:
            if self.on:
                self.state = s

    def step(self, now=None):
        """One look at the Quest: read the newest log when a game could have ended since the last read, and tell any
        game that has, and the match when it is over. Returns the new tips (a list, often empty)."""
        now = time.monotonic() if now is None else now
        host = self.host_of()
        if not host:
            raise fetch.QuestUnreachable('no Quest address')
        base = f'http://{fetch.normalize_host(host)}'
        try:
            listing = fetch._listing(f'{base}/getListing?path=logs')
        except (urllib.error.URLError, OSError, ValueError, KeyError, TypeError) as e:
            raise fetch.QuestUnreachable(str(e)) from None
        logs = [(log_time(str(f.get('name'))), str(f.get('name')), int(f.get('size') or 0)) for f in listing
                if isinstance(f, dict) and f.get('type') == 'file' and fetch.LOG_NAME.match(str(f.get('name', '')))]
        logs = [x for x in logs if x[0]]
        if not logs:
            self._state('no_match')
            return []
        _, name, size = max(logs)
        if size > fetch.MAX_LOG:
            self._state('no_match')
            return []
        new_log = name != self.name
        self.name = name
        if not new_log and (now < self.next_at or size - self.read_size < MIN_GROW):
            return []
        url = f'{base}/downloadFile?path=' + urllib.parse.quote('logs/' + name)
        try:
            with fetch._open(url, timeout=60) as r:
                data = r.read(fetch.MAX_LOG + 1)
        except (urllib.error.URLError, OSError) as e:
            raise fetch.QuestUnreachable(str(e)) from None
        self.read_size = size
        with self.lock:
            self.reads += 1
        text = data.decode('utf-8', errors='replace')
        ms = recent_matches(text, name)
        m = ms[-1] if ms else None
        gap = max(MIN_GAP, self.every() or 0)       # never sooner than the player set
        if m is None or m.get('end'):
            self.next_at = now + max(gap, IDLE_GAP if m is None or m['ai'] else ONLINE_GAP)
        elif not m['ai']:
            self.next_at = now + max(gap, ONLINE_GAP)
        else:
            self.next_at = now + max(gap, points_to_end(m) * POINT)
        if m is None:
            self._state('no_match')
            return []
        if not m['ai']:
            self._state('online')
            return []
        self._state('watching')
        done = [((x['date'], x['start'], i), x) for x in ms if x['ai'] for i, g in enumerate(x['games']) if g['points'] and finished(g)]
        # a match played out: its last game finished and the log says it is over (one stopped early gets no match tip)
        over = [((x['date'], x['start']), x) for x in ms if x['ai'] and x.get('end') and x['games']
                and x['games'][-1]['points'] and finished(x['games'][-1])]
        if self.seen is None:               # what had happened before the trainer was switched on is not told
            self.seen = {k for k, _ in done}
            self.told = {k for k, _ in over}
            return []
        new = [(k, x) for k, x in done if k not in self.seen]
        self.seen |= {k for k, _ in new}
        out = []
        if new:
            (_, _, gi), x = new[-1]         # games that ended since the last read: the latest is told
            out.append(self._keep(game_tip(x, gi, self.hand_of())))
        for k, x in over:                   # then the match, once, even when its end is logged a read after its last game
            if k not in self.told:
                self.told.add(k)
                out.append(self._keep(match_tip(x, self.hand_of())))
        return out
