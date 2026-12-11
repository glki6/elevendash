"""The training plan's numbers: one item for each clear weakness the finder (kinds.py) finds, ranked by what it costs.

An item is a kind of ball. Every number is over the player's matches at the plan's level, and every number the plan shows
is also worked out as it stood after each earlier session (Level.at), so the plan is the last step of its own history.

  now      the share of balls of the kind landed over the recent window: the latest sessions that hold RECENT_POINTS
           points. A try is every ball of the kind, hit or not reached.
  gain     what reaching the target is worth a match, in points: the balls a match that fail beyond the target (the
           finder's extra, less the GAP_MIN the target leaves) over the recent window when the kind is rated there, else
           over every match, times what landing a ball of that kind is worth (the share of points won after one lands,
           over every match). Items rank by it, so an item at its target yields to one still short of it.
  target   the share to land for a miss rate at most kinds.GAP_MIN above other balls that came just as fast, the
           finder's own line between a weakness and none, from the row the gain comes from. With that row over the recent
           window it is now plus the gap still to close, so that now and target count the same balls (the finder compares
           only balls with a known speed in a band that holds enough other balls); otherwise the share the row implies.
  status   reached when the recent window has balls enough to rate the kind and its gap to other balls that came just as
           fast is under kinds.GAP_MIN: no longer a weakness there. Otherwise working: too few recent balls is no evidence
           of a fix. Reaching the target moves an item to the keep-it-up group; it leaves the plan when every match at the
           level no longer shows a clear weakness, or six others cost more. The status is the comparison that found the
           item, so an item never ranks as a weakness and counts as reached in the same window (a target from the
           player's own better sessions sat at their average whenever sessions differed only by chance, which made
           reaching it a coin flip).
  on       whether the kind was on the plan as it stood then: a clear weakness over every match so far, and among the
           MAX_ITEMS that were worth most. The plan's history marks the sessions it was not.
"""
import math
from collections import Counter, namedtuple

from . import kinds

MAX_ITEMS = 6
RECENT_POINTS = 1000                    # points the recent window holds, at least (whole sessions)
TREND_TRIES = 10                        # tries a session needs to be a point on the item's trend
MOVE_MIN, MOVE_Z = 20, 1.64             # tries each side of a change, and the gap that turns up by chance one time in ten

# One session at the plan's level: n its place among all sessions, key and date its first match's, matches and points
# those at the level, tally a kinds.Tally of their records.
Session = namedtuple('Session', 'n key date matches points tally')
# One kind of ball as the plan stands after a session. now_*, was_* and all_* are tries and landed balls over the recent
# window, the sessions before it and every session so far; worth is the share of points won after a ball of the kind
# landed; row is the finder's Weakness the gain, target and status come from (scope 'recent' when the recent window rates
# the kind, else 'all'; None when the kind is rated nowhere yet); gain is in points a match; on as above.
Standing = namedtuple('Standing', 'key kind now_n now_ok was_n was_ok all_n all_ok matches worth row scope gain on')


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


def gain(row, worth):
    """What reaching the target is worth a match, in points, from a finder row."""
    gap = row.rate - row.yardstick
    return 0.0 if gap <= kinds.GAP_MIN else row.extra * (1 - kinds.GAP_MIN / gap) * worth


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


class Level:
    """The player's sessions at the plan's level, oldest first (Session), and the plan as it stood after any of them."""

    def __init__(self, sessions):
        self.sessions = list(sessions)
        self.points = [s.points for s in self.sessions]

    def start(self, k=None):
        """Index of the first session of the recent window as it stood after session k (the last when None)."""
        return recent_start(self.points, len(self.sessions) - 1 if k is None else k)

    def at(self, k, asked=None):
        """(standings, rated, clear) as the plan stood after session k (an index). standings: {key: Standing} for each clear
        weakness, or, with asked ({key: kind tuple}), for those kinds, clear or not; on marks the MAX_ITEMS clear ones worth
        most. rated: how many kinds had balls enough to be rated; clear: how many were clear weaknesses."""
        start = self.start(k)
        every, recent, before = kinds.Tally(), kinds.Tally(), kinds.Tally()
        for i, s in enumerate(self.sessions[:k + 1]):
            every.update(s.tally)
            (recent if i >= start else before).update(s.tally)
        matches = sum(s.matches for s in self.sessions[:k + 1])
        rows = {w.key: w for w in kinds.finder(every, matches)}
        in_window = {w.key: w for w in kinds.finder(recent, sum(s.matches for s in self.sessions[start:k + 1]))}

        def standing(key, kind):
            got = lambda t: t.seen.get(kind, _NONE)       # noqa: E731
            now_, was, ever = got(recent), got(before), got(every)
            landed = ever['n'] - ever['failed']
            worth = ever['won'] / landed if landed else 0.0
            row, scope = (in_window[key], 'recent') if key in in_window else (rows.get(key), 'all')
            return Standing(key, kind, now_['n'], now_['n'] - now_['failed'], was['n'], was['n'] - was['failed'], ever['n'],
                            landed, matches, worth, row, scope if row else None, None if row is None else gain(row, worth), False)

        clear = sorted((standing(key, w.kind) for key, w in rows.items() if w.clear), key=lambda s: (-s.gain, s.key))
        top = {s.key for s in clear[:MAX_ITEMS]}
        found = {s.key: s for s in clear} if asked is None else {key: standing(key, kind) for key, kind in asked.items()}
        out = {key: s._replace(on=key in top) for key, s in found.items()}
        return out, len(rows), len(clear)

    def plan(self):
        """(the plan's items, worth most first and at most MAX_ITEMS, how many kinds were rated, how many were clear)."""
        found, rated, clear = self.at(len(self.sessions) - 1)
        return [s for s in sorted(found.values(), key=lambda s: (-s.gain, s.key)) if s.on], rated, clear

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
