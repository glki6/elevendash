"""Signs that a log was not read properly.

elevendash reads the game's debug log, which the game is free to change with any update. A changed line usually does
not stop the build: matches go missing, or their numbers come out quietly wrong. So every build checks each log for
what a misread looks like and says so. The limits sit far from anything in the logs checked so far (35 logs, 544
matches: none is reported), so a warning means the log is unlike those, not that a number moved a little.

check_log(path, matches) returns the problems of one log as short sentences; nothing here raises or stops a build.
Each sentence is English; the older ones also carry the same sentence in Traditional Chinese (.zh), unused while the
app is English only.

Online, some game versions have been seen to count every point twice (a second, shotless point right after each real
one, at the same score). follow_on() finds that, and points lost between two others, from the scores alone.
"""

from .names import measured

# Lines the reader depends on, counted in the raw log.
SCORE = 'updating gameScore side'
CONTACT = 'MyCollision:'
AFTER_HIT = 'postCollisionState:'
OPPONENT = 'from opponent: pos:'

ISSUES = 'https://github.com/glki6/elevendash/issues'


class Note(str):
    """A problem as an English sentence, with the same sentence in Traditional Chinese on .zh."""
    zh = ''


def note(en, zh):
    n = Note(en)
    n.zh = zh
    return n


def pairs(problems):
    """{log name: [sentences]} as plain data for the app: {log name: [{'en': ..., 'zh': ...}]}."""
    return {name: [{'en': str(x), 'zh': getattr(x, 'zh', '') or str(x)} for x in found] for name, found in (problems or {}).items() if found}


def _finished(game):
    a = sum(p['winner'] == 'A' for p in game['points'])
    b = len(game['points']) - a
    return max(a, b) >= 11 and abs(a - b) >= 2


def played_out(m):
    """Whether a match was played to its end: only such matches count."""
    return bool(m.get('end') and m['games']) and _finished(m['games'][-1])


def no_state(matches):
    """[(kind of hit, how many have no state of their own, of how many)] for each kind most of which have none. By
    kind, because a game update can stop logging one alone: 0.477 did the AI's serves, 15% of all hits."""
    kinds = {}
    for m in matches:
        for p in (p for g in m['games'] for p in g['points']):
            for i, e in enumerate(e for e in p['track'] if e['k'] == 'hit'):
                who = 'your' if e['side'] == m['you'] else "the AI's" if m['ai'] else "your online opponent's"
                n = kinds.setdefault(f"{who} {'rally shots' if i else 'serves'}", [0, 0])
                n[0] += not measured(e)
                n[1] += 1
    return [(kind, bare, n) for kind, (bare, n) in kinds.items() if n >= 20 and bare > n / 2]


def follow_on(games):
    """Whether each point's score follows on from the point before it, within each game: (still, still_bare, jumps).
    still: points after which the score did not change, so the same point was counted twice (a score line read
    twice); still_bare: how many of those have no shots; jumps: places where the score moved on by more than the
    point before it won, so points between them were not read. Any game length."""
    still = still_bare = jumps = 0
    for g in games:
        ps = g['points']
        for a, b in zip(ps, ps[1:]):
            if a.get('score') is None or b.get('score') is None:
                continue
            if list(b['score']) == list(a['score']):
                still += 1
                still_bare += not a['hits']
                continue
            want = list(a['score'])
            want[0 if a['winner'] == 'A' else 1] += 1
            jumps += list(b['score']) != want
    return still, still_bare, jumps


def check_log(path, matches):
    """What looks wrong in one log, given what extract_log made of it. An empty list for a log that reads as usual."""
    from .logstore import open_text
    with open_text(path) as f:
        text = f.read()
    n = {k: text.count(k) for k in (SCORE, CONTACT, AFTER_HIT, OPPONENT)}
    found = []
    if not matches:
        # a launch with no match played has neither; one of them alone means the match start was not recognised
        if n[SCORE] >= 20 or n[CONTACT] >= 200:
            found.append(note(f'no match was found, though it holds {n[SCORE]} score lines and {n[CONTACT]} ball contacts',
                              f'找不到任何比賽，但裡面有 {n[SCORE]} 行比分和 {n[CONTACT]} 次擊球'))
        return found
    games = [g for m in matches for g in m['games']]
    points = [p for g in games for p in g['points']]
    hits = sum(len(p['hits']) for p in points)
    if not points:
        if n[CONTACT] >= 200:
            found.append(note(f'{len(matches)} matches were found but no points, though it holds {n[CONTACT]} ball contacts',
                              f'找到 {len(matches)} 場比賽，但沒有任何一分，雖然裡面有 {n[CONTACT]} 次擊球'))
        return found
    still, still_bare, jumps = follow_on(games)
    if still >= 2:
        shots = (' (none of them has a shot)' if still_bare == still else f' ({still_bare} of them have no shots)'
                 if still_bare else '')
        found.append(Note(f'{still} points did not change the score{shots}, so they look counted twice: the point '
                          'totals and game scores of its matches are too high'))
    if jumps >= 2:
        found.append(Note(f'the score jumps {jumps} times from one point to the next, so points between them were '
                          'not read'))
    bare = sum(1 for p in points if not p['hits']) - still_bare     # the ones counted twice are said above
    if len(points) >= 20 and bare > 0.2 * len(points):
        found.append(note(f'{bare} of {len(points)} points have no shots', f'{len(points)} 分之中有 {bare} 分沒有任何擊球'))
    if hits >= 50 and n[AFTER_HIT] < 0.3 * hits:
        found.append(note(f'the ball\'s state after a hit is missing for most shots ({n[AFTER_HIT]} for {hits} shots): speed and spin '
                          'would be measured as the ball arrived, not as it left the bat',
                          f'大部分擊球缺少擊球後的球況（{hits} 板只有 {n[AFTER_HIT]} 筆）：球速和旋轉會按來球而不是離拍時計算'))
    else:
        found += [Note(f"the ball's state after a hit is missing for {bare} of {n} of {kind}: their speed is measured as "
                       'the ball arrived, not as it left the bat, and their spin is not known') for kind, bare, n in no_state(matches)]
    # every game but a match's last ran to its end, so one that did not has lost points
    short = sum(1 for m in matches for g in m['games'][:-1] if not _finished(g))
    if short >= 2:
        found.append(note(f'{short} games stop short of a finished score, so some of their points were not read',
                          f'{short} 局沒有打到完整的比分，所以其中有些分沒有讀到'))
    lost = sum(1 for m in matches if not m['ai'])
    if lost and not n[OPPONENT]:
        found.append(note(f'{lost} matches are neither against the AI nor online, so their opponent was not recognised',
                          f'{lost} 場比賽既不是對 AI 也不是線上對戰，所以認不出對手'))
    if any(m['ai'] and m['difficulty'] is None and played_out(m) for m in matches):
        found.append(note('matches against the AI have no level, so they were left out', '對 AI 的比賽沒有等級'))
    if any(not m.get('date') for m in matches):
        found.append(note('matches have no date', '比賽沒有日期'))
    return found


def advice(problems):
    """Lines to print under the problems found: {log name: [sentences]}."""
    if not problems:
        return []
    out = ['', 'Warning: some logs did not read as expected. A game update may have changed the log format, and numbers',
           'from these logs may be wrong or missing:']
    for name, found in problems.items():
        out += [f'  {name}: {s}' for s in found]
    out += [f'Please report it at {ISSUES} (with a redacted copy of one such log if you can: elevendash redact LOG OUT).']
    return out
