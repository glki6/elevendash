"""The training plan's numbers: one item for each clear weakness the finder (kinds.py) finds, ranked by what it costs.

An item is a kind of ball. Every number is over the player's matches at the plan's level, and every number the plan shows
is also worked out as it stood after each earlier session (Level.at), so the plan is the last step of its own history.

  now      the share of balls of the kind landed over the recent window: the latest sessions that hold RECENT_POINTS
           points. A try is every ball of the kind, hit or not reached.
  gain     what playing the kind as well as other balls that came just as fast is worth a match, in points: the balls
           a match that fail beyond those other balls (the finder's extra: the whole gap) over the recent window when the
           kind is rated there, else over every match, each landed instead of missed and winning its point as often as one
           of the kind does once landed (over every match). A ball the opponent plays again once you land it (a chop after a
           chop) counts the next one too: the next is the same kind, missed as often, so landing it pays only when the run
           of them ends (see gain). Items rank by it, so an item closing its gap yields to one that has not, and the ones
           still to work on rank before the ones reached (see status), whatever is left of a reached gap. A clear
           weakness worth under MIN_GAIN both lately and over every match (a rare ball, or one that costs little once
           landed) takes no place on the plan: the page names it apart. The every-match worth keeps an item on as the
           player closes its gap; the recent one puts a kind that has only lately become common on at once.
  target   the share to land for a miss rate at most kinds.GAP_MIN above other balls that came just as fast, the
           finder's own line between a weakness and none, from the row the gain comes from. With that row over the recent
           window it is now plus the gap still to close, so that now and target count the same balls (the finder compares
           only balls with a known speed in a band that holds enough other balls); otherwise the share the row implies.
  status   reached when the recent window has balls enough to rate the kind and its gap to other balls that came just as
           fast is under kinds.GAP_MIN: no longer a weakness there. Otherwise working: too few recent balls is no evidence
           of a fix. Reaching the target moves an item to the keep-it-up group; it leaves the plan when every match at the
           level no longer shows a clear weakness, or MAX_ITEMS others fill the plan. The status is the comparison that found the
           item, so an item never ranks as a weakness and counts as reached in the same window (a target from the
           player's own better sessions sat at their average whenever sessions differed only by chance, which made
           reaching it a coin flip).
  on       whether the kind was on the plan as it stood then: a clear weakness over every match so far, worth MIN_GAIN or
           more (see gain), and among the MAX_ITEMS that took a place: the ones still to work on first, worth most first,
           then reached ones in the places left, so a kind reached lately never keeps one still to work on off the plan.
           The plan's history marks the sessions it was not.

Level.lately names the kinds that have shown clearly worse than balls just as fast lately but are not on the plan yet,
because the plan reads every match (for stability) and a weakness that appears lately joins it late, the later the more
sessions have been played. A kind is named when it is clear in the recent window and the window just before it, which
shares no session with it, rates it a gap of GAP_MIN or more, and it is not clear over every match. The windows are kept
apart on purpose: two windows that overlap both turn clear from one bad session in the part they share, which is no
persistence. It claims only that the kind is worse than those balls lately, not that it got worse over time, and it is
shown beside the plan, never entered in it.
"""
import math
from collections import Counter, namedtuple

from . import kinds

MAX_ITEMS = 6
MIN_GAIN = 0.05                         # points a match: a clear weakness worth less lately and over every match takes no place
V_PRIOR = 10                            # landed balls' weight of the player's other balls in a kind's share of points won (gain)
RECENT_POINTS = 1000                    # points the recent window holds, at least (whole sessions)
TREND_TRIES = 10                        # tries a session needs to be a point on the item's trend
MOVE_MIN, MOVE_Z = 20, 1.64             # tries each side of a change, and the gap that turns up by chance one time in ten

# One session at the plan's level: n its place among all sessions, key and date its first match's, matches and points
# those at the level, tally a kinds.Tally of their records.
Session = namedtuple('Session', 'n key date matches points tally')
# One kind of ball as the plan stands after a session. now_*, was_* and all_* are tries and landed balls over the recent
# window, the sessions before it and every session so far; worth is the share of points won after a ball of the kind
# landed; row is the finder's Weakness the gain, target and status come from (scope 'recent' when the recent window rates
# the kind, else 'all'; None when the kind is rated nowhere yet); gain is in points a match; on as above. again is the
# share of landed balls of the kind followed by another of it in the point (over every match); scope_matches the matches
# the row counts (the recent window's or every match's); whole is the gain over every match (the floor reads it), None
# when the kind is rated nowhere.
Standing = namedtuple('Standing', 'key kind now_n now_ok was_n was_ok all_n all_ok matches worth row scope gain on again '
                                  'scope_matches whole')

# What the finders give for the plan as it stood after one session: the recent window's first session (start), the
# tallies over every session so far, the recent window and the sessions before it, the matches in all and in the window,
# the finder's rows over every match (rows) and over the window (in_window), by key, and the share of points won after a
# ball that the next of the point did not repeat (won_after).
View = namedtuple('View', 'start every recent before matches recent_matches rows in_window won_after')


def pc(a, b):
    return round(100 * a / b, 1) if b else None


def now(s):
    """The share landed in the recent window, 0 to 1, or None without a try."""
    return s.now_ok / s.now_n if s.now_n else None


def target(s):
    """The share to land, 0 to 1, or None while the kind is rated nowhere."""
    if s.row is None:
        return None
    if s.scope == 'recent' and s.now_n:
        return min(1.0, max(0.0, now(s) + s.row.rate - s.row.yardstick - kinds.GAP_MIN))
    return max(0.0, 1 - s.row.yardstick - kinds.GAP_MIN)


def status(s):
    return 'reached' if s.scope == 'recent' and s.row.rate - s.row.yardstick < kinds.GAP_MIN else 'working'


def state(s):
    """One letter for the plan's history: - not on the plan then, 0 reached (keep it up), 1 on the plan and working."""
    return '-' if not s.on else '0' if status(s) == 'reached' else '1'


def gain(row, seen, won_after):
    """What playing a kind as well as other balls that came just as fast is worth a match, in points, from a finder row,
    the kind's counts over every match (kinds.Tally.seen) and the share of points won after any landed ball that the
    next ball of the point did not repeat (won_after). Each extra miss a match is landed instead. Once a ball of the
    kind lands, the next ball in the point is another of it with q (seen again), missed at the usual rate y; once a
    run of them ends landed, the point is won with v (seen won_on, pulled toward won_after by V_PRIOR balls, so a kind
    rarely landed is not worth nothing). Landing one then wins with v(1-q)/(1-(1-y)q): v when the kind is never played
    again, less when it is, since the next one may still be missed. So the worth is at most the extra misses a match."""
    if row.rate <= row.yardstick:
        return 0.0
    landed = seen['n'] - seen['failed']
    q = min(seen['again'] / landed, 1.0) if landed > 0 else 0.0
    v = (seen['won_on'] + V_PRIOR * won_after) / (max(landed - seen['again'], 0) + V_PRIOR)
    d = 1 - (1 - row.yardstick) * q
    return row.extra * v * (1 - q) / d if d > 0 else 0.0


WIN_MIN_MATCHES = 20                    # fewest matches, with 3 won and 3 lost, behind the more-wins estimate
WIN_SLOPE_HOLD = 1e-3                   # how hard the fit's slope is held back (see more_wins)


def more_wins(shares, won, extra):
    """About how many more of every 100 matches would be won with `extra` more of each match's points won (a share of the
    points, 0 to 1), from how winning went with the share of points won in these matches (shares, won: one each): a
    logistic fit of won on share, its slope held back a little (WIN_SLOPE_HOLD) so that matches whose wins and losses
    split cleanly by points still give an answer, then every match moved up by `extra`. Matches are not all alike, so
    this is far less than a model of points played alike would say. None with fewer than WIN_MIN_MATCHES matches, fewer
    than 3 won or 3 lost, or nothing to add."""
    n, w = len(shares), sum(1 for x in won if x)
    if n < WIN_MIN_MATCHES or w < 3 or n - w < 3 or extra <= 0:
        return None
    f = lambda a, b, x: 1 / (1 + math.exp(-max(-60.0, min(60.0, a + b * (x - 0.5)))))     # noqa: E731
    a = b = 0.0
    for _ in range(200):                        # Newton's method on the two numbers
        ga = gb = haa = hab = hbb = 0.0
        for x, y in zip(shares, won):
            p, z = f(a, b, x), x - 0.5
            ga += (1 if y else 0) - p
            gb += ((1 if y else 0) - p) * z
            h = p * (1 - p)
            haa += h; hab += h * z; hbb += h * z * z
        gb -= WIN_SLOPE_HOLD * b
        hbb += WIN_SLOPE_HOLD
        det = haa * hbb - hab * hab
        if det <= 0:
            break
        da, db = (hbb * ga - hab * gb) / det, (haa * gb - hab * ga) / det
        a, b = a + da, b + db
        if abs(da) + abs(db) < 1e-9:
            break
    return 100 * sum(f(a, b, x + extra) - f(a, b, x) for x in shares) / n


def recent_start(points, k, floor=RECENT_POINTS):
    """The first of the latest sessions up to k that hold `floor` points between them (all of them when they hold fewer)."""
    start, held = k + 1, 0
    while start > 0 and held < floor:
        start -= 1
        held += points[start]
    return start


def moved(ok_a, n_a, ok_b, n_b):
    """1 when the second share is clearly above the first, -1 clearly below, 0 no clear change or too few tries."""
    if n_a < MOVE_MIN or n_b < MOVE_MIN:
        return 0
    pool = (ok_a + ok_b) / (n_a + n_b)
    se = math.sqrt(pool * (1 - pool) * (1 / n_a + 1 / n_b))
    d = ok_b / n_b - ok_a / n_a
    return 0 if not se or abs(d) / se < MOVE_Z else 1 if d > 0 else -1


_NONE = Counter()


def small(s):
    """Whether a clear weakness is worth too little for a place on the plan: under MIN_GAIN lately and over every match."""
    return max(s.gain, s.whole) < MIN_GAIN


class Level:
    """The player's sessions at the plan's level, oldest first (Session), and the plan as it stood after any of them."""

    def __init__(self, sessions):
        self.sessions = list(sessions)
        self.points = [s.points for s in self.sessions]

    def start(self, k=None):
        """Index of the first session of the recent window as it stood after session k (the last when None)."""
        return recent_start(self.points, len(self.sessions) - 1 if k is None else k)

    def _view(self, k):
        """The finders' rows for the plan as it stood after session k (see View)."""
        start = self.start(k)
        every, recent, before = kinds.Tally(), kinds.Tally(), kinds.Tally()
        for i, s in enumerate(self.sessions[:k + 1]):
            every.update(s.tally)
            (recent if i >= start else before).update(s.tally)
        matches = sum(s.matches for s in self.sessions[:k + 1])
        recent_matches = sum(s.matches for s in self.sessions[start:k + 1])
        ends = sum(c['n'] - c['failed'] - c['again'] for c in every.seen.values())
        return View(start, every, recent, before, matches, recent_matches,
                    {w.key: w for w in kinds.finder(every, matches)}, {w.key: w for w in kinds.finder(recent, recent_matches)},
                    sum(c['won_on'] for c in every.seen.values()) / ends if ends > 0 else 0.5)

    @staticmethod
    def _standing(v, key, kind):
        """One kind as the plan stands in view v (not on the plan: callers set `on`)."""
        got = lambda t: t.seen.get(kind, _NONE)       # noqa: E731
        now_, was, ever = got(v.recent), got(v.before), got(v.every)
        landed = ever['n'] - ever['failed']
        worth = ever['won'] / landed if landed else 0.0
        row, scope = (v.in_window[key], 'recent') if key in v.in_window else (v.rows.get(key), 'all')
        worth_of = lambda w: None if w is None else gain(w, ever, v.won_after)      # noqa: E731
        return Standing(key, kind, now_['n'], now_['n'] - now_['failed'], was['n'], was['n'] - was['failed'], ever['n'],
                        landed, v.matches, worth, row, scope if row else None, worth_of(row), False,
                        ever['again'] / landed if landed else 0.0, v.recent_matches if scope == 'recent' else v.matches,
                        worth_of(v.rows.get(key)))

    def lately(self):
        """The kinds worse than balls just as fast lately but not yet over every match, as Standings (scope 'recent', on
        False), most worth first, then by key: clear in the recent window W after the last session; rated in the window
        just before it with a gap of GAP_MIN or more (no z test there: a rare kind would otherwise have to pass two of
        them); not clear over every match, so not on the plan; and worth MIN_GAIN or more over W's own row. Empty when no
        session comes before W."""
        v = self._view(len(self.sessions) - 1)
        if v.start == 0:
            return []
        prior = self.sessions[self.start(v.start - 1):v.start]
        tally = kinds.Tally()
        for s in prior:
            tally.update(s.tally)
        gaps = {w.key: w.rate - w.yardstick for w in kinds.finder(tally, sum(s.matches for s in prior))}
        found = (self._standing(v, key, w.kind) for key, w in v.in_window.items()
                 if w.clear and gaps.get(key, 0) >= kinds.GAP_MIN and not (key in v.rows and v.rows[key].clear))
        return sorted((s for s in found if s.gain >= MIN_GAIN), key=lambda s: (-s.gain, s.key))

    def at(self, k, asked=None):
        """(standings, rated, clear) as the plan stood after session k (an index). standings: {key: Standing} for each clear
        weakness, or, with asked ({key: kind tuple}), for those kinds, clear or not; on marks the MAX_ITEMS clear ones that
        are not small (worth under MIN_GAIN lately and over every match), the ones still to work on before the reached
        ones, each worth most first. rated: how many kinds had balls enough
        to be rated; clear: how many were clear weaknesses."""
        v = self._view(k)
        clear = sorted((self._standing(v, key, w.kind) for key, w in v.rows.items() if w.clear), key=lambda s: (-s.gain, s.key))
        top = {s.key for s in sorted((s for s in clear if not small(s)), key=lambda s: status(s) == 'reached')[:MAX_ITEMS]}
        found = {s.key: s for s in clear} if asked is None else {key: self._standing(v, key, kind) for key, kind in asked.items()}
        out = {key: s._replace(on=key in top) for key, s in found.items()}
        return out, len(v.rows), len(clear)

    def compared(self):
        """How many balls the every-match finder compared after the last session: the balls of the rows it rated (a kind
        with balls enough, in the speed bands where the other balls of its role number enough), clear or not."""
        return sum(w.n for w in self._view(len(self.sessions) - 1).rows.values())

    def plan(self):
        """(the plan's items, at most MAX_ITEMS: the ones still to work on before the ones reached, each worth most first; how
        many kinds were rated, how many were clear, and the small clear ones, worth most over every match first)."""
        found, rated, clear = self.at(len(self.sessions) - 1)
        ranked = sorted(found.values(), key=lambda s: (-s.gain, s.key))
        items = sorted((s for s in ranked if s.on), key=lambda s: status(s) == 'reached')
        return items, rated, clear, sorted((s for s in ranked if small(s)), key=lambda s: (-s.whole, s.key))

    def history(self, items):
        """{key: [Standing after each session]} for the items, each as the plan's rules would have counted it then."""
        asked = {s.key: s.kind for s in items}
        out = {key: [] for key in asked}
        for k in range(len(self.sessions)):
            for key, s in self.at(k, asked)[0].items():
                out[key].append(s)
        return out

    def trend(self, s):
        """The item's rows for plan_trend: its share landed in each session with TREND_TRIES tries or more."""
        first = self.sessions[self.start()].n
        out = []
        for ss in self.sessions:
            c = ss.tally.seen.get(s.kind, _NONE)
            if c['n'] >= TREND_TRIES:
                out.append({'key': f'{s.key}|{ss.n}', 'item': s.key, 'session': ss.n, 'sessionKey': ss.key, 'date': ss.date,
                            'value': pc(c['n'] - c['failed'], c['n']), 'tries': c['n'], 'recent': int(ss.n >= first)})
        return out

    def progress(self, hist):
        """The item's row for plan_progress from its history: when it joined the plan (first state 1) and how its number
        has gone since, with the same one-in-ten rule for calling a change clear. An item joins when its number is low, and
        a low number is partly bad luck, so some rise afterwards would come without any practice."""
        ss, key = self.sessions, hist[-1].key
        states = ''.join(state(h) for h in hist)
        run = len(states.rstrip(states[-1]))      # where the latest unbroken run of the current state began
        row = {'key': key, 'state': states[-1], 'states': states, 'ever': int('1' in states),
               'runSession': ss[run].n, 'runDate': ss[run].date, 'sessionsKnown': len(states) - states.count('-')}
        if row['ever']:
            e = states.index('1')
            then, since = hist[e], Counter()
            for s in ss[e + 1:]:
                since.update(s.tally.seen.get(then.kind, _NONE))
            since_ok = since['n'] - since['failed']
            row.update({'session': ss[e].n, 'sessionKey': ss[e].key, 'date': ss[e].date,
                        'sessionsOn': states[e:].count('1'), 'sessionsFrom': len(states) - e,
                        'sessionsSince': len(states) - 1 - e, 'matchesSince': sum(s.matches for s in ss[e + 1:]),
                        'then': pc(then.now_ok, then.now_n), 'thenTries': then.now_n,
                        'thenGain': None if then.gain is None else round(then.gain, 2),
                        'since': pc(since_ok, since['n']), 'sinceTries': since['n'],
                        'move': moved(then.now_ok, then.now_n, since_ok, since['n'])})
        return row

    def history_rows(self, hist):
        """The item's rows for plan_history: its state and what it was worth after each session."""
        return [{'key': f"{h.key}|{s.n}", 'item': h.key, 'session': s.n, 'sessionKey': s.key, 'date': s.date,
                 'state': state(h), 'gain': None if h.gain is None else round(h.gain, 2)} for s, h in zip(self.sessions, hist)]
