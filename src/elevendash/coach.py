"""The coaching brief: everything the player's own AI needs to write them a coaching plan, in one paste.

A brief holds the coaching rules (plans.rules), the measured facts (facts.py: the ball as the game logs it, every
fact with an id), what happened since the earlier plans the player kept (plans.history), passages from the player's
own coaching books for the measures worth practising (books.py; or, when their AI has the books itself, a request to
cite them by title and page), and the answer format: one JSON object the player pastes back into the dashboard, which
checks it against these facts (plans.check). Written from the built data, never from the logs: match data only (no
log lines, tokens, account details or names). English.

Three lengths, picked before it is made (facts.LENGTHS):
- short: breakdowns and ball machine presets only for the plan items worth practising, five sessions. For a small model.
- standard: every plan item broken down, eight sessions, the eight kinds of ball missed most. For most AI chats.
- detailed: more breakdowns of each item (timing, rising or falling, incoming speed), twenty sessions, twelve kinds
  of ball missed most. For a large model.

A plan has one item for each kind of ball the player clearly fails more than other balls that came just as fast: none for
a player with no such kind, whose brief then stands on the match-level facts, the kinds of ball missed most and the
sessions.

Copying a brief keeps it: latest(keep=True) writes export/coaching/brief-<date>-<time>-<length>.md, named after the
end of the newest match in the data, and beside it the same name with .json: the facts it gave and the passage ids
(with where each passage is from, not its text), so an answer naming that brief is checked against what its AI read
(kept). A brief made again for the same data and length replaces the file (a plan kept since then changes its
earlier-plans part, and a book added or taken out its passages).
"""
import hashlib
import json
import os
import re
from datetime import datetime, timedelta

from . import __version__, books, facts, plans, practice

LENGTHS = tuple(facts.LENGTHS)
LENGTH = 'standard'     # the one picked unless the player picks another
FOLDER = os.path.join('export', 'coaching')  # in the workspace
NAME = re.compile(r'brief-(\d{4}-\d\d-\d\d-\d{4})-(short|standard|detailed)(?:-[0-9a-f]{6})?\Z')
_made = {}              # (build, length) -> (what it was made from, the brief): asking again for the same data is quick


def _rows(build, name):
    try:
        with open(os.path.join(build, name + '.json'), encoding='utf-8') as f:
            got = json.load(f)
    except (OSError, ValueError):
        return []
    return got.get('rows') or [] if isinstance(got, dict) else []


def _ended(day, start, end):
    """When a match (or session) ended: its date and end time, the next day when it ended past midnight."""
    try:
        e = datetime.strptime(f'{day} {end[:5]}', '%Y-%m-%d %H:%M')
        return e + timedelta(days=1) if end[:5] < (start or '00:00')[:5] else e
    except (TypeError, ValueError):
        return None


def stamp(build):
    """When the newest match against the AI in the built data ended, as 'YYYY-MM-DD HH:MM', or None. It names the
    brief: new matches give a new one."""
    ends = [_ended(m.get('date'), m.get('start'), m.get('end')) for m in _rows(build, 'matches')]
    ends = [e for e in ends if e]
    return max(ends).strftime('%Y-%m-%d %H:%M') if ends else None


def name_of(when, length=LENGTH, patches=()):
    """brief-2026-02-04-2150-standard for the data up to the match that ended at `when`. patches: the game's patches it
    counts, if the logs name them: they end the name, so a brief over others does not take this one's place."""
    over = '-' + hashlib.sha256('|'.join(patches).encode()).hexdigest()[:6] if patches else ''
    return 'brief-' + when.replace(':', '').replace(' ', '-') + '-' + length + over


def _check(length):
    if length not in LENGTHS:
        raise ValueError(f'length must be one of {", ".join(LENGTHS)}')


def _signature(build, root):
    """What a brief is made from: the built data and the plans kept, by their files' times and sizes, and the books."""
    out = []
    for p in (os.path.join(build, 'plan.json'), os.path.join(build, 'plan_window.json'), os.path.join(build, 'matches.json'),
              os.path.join(build, practice.FILE),
              os.path.join(root, plans.FILE) if root else ''):
        try:
            st = os.stat(p)
            out.append((st.st_mtime_ns, st.st_size))
        except OSError:
            out.append(None)
    out.append(books.signature(root) if root else None)
    return tuple(out)


NO_BOOKS = {'text': books.NONE, 'mode': 'passages', 'books': 0, 'sources': [], 'passages': []}


def make(build, length=LENGTH, root=None):
    """The brief for the data as it is now: {'name', 'stamp', 'length', 'text', 'pack', 'facts', 'books'}. root: the
    workspace, whose kept plans (plans.json) the brief reports on and whose books it takes passages from (books:
    books.section's {'text', 'mode', 'books', 'sources', 'passages'}). ValueError when there is no match data or no
    plan level yet (no matches against the AI at one level)."""
    _check(length)
    when = stamp(build)
    if not when:
        raise ValueError('there is no match data against the AI yet')
    sig = _signature(build, root)
    hit = _made.get((os.path.abspath(build), length))
    if hit and hit[0] == sig:
        return dict(hit[1])
    records = plans.load(root) if root else []
    history = []
    if plans.active(records):
        rows = [r for r in facts.shots(build) if r.get('vs') == 'AI']
        history = plans.history(records, rows, prows=practice.rows(build))
    pack, _ = facts.pack(build, history, length)
    evidence, items = facts.text(pack), len(pack['plan'])
    shelf = books.section(root, pack, length) if root else dict(NO_BOOKS)
    name = name_of(when, length, pack['player']['patches'])
    text = '\n'.join([
        f'# Table tennis coaching brief ({length})', '',
        f'Brief: {name}. From the player\'s own Eleven Table Tennis (VR) game logs, their matches against the game\'s AI '
        f'up to the one that ended {when}. Made by Eleven Dashboard {__version__}. Match data only: no names, accounts '
        'or log lines.', '',
        'How to use it: paste all of this into your own AI chat. It answers with a coaching plan as JSON. Copy its whole '
        'answer and paste it into the Eleven Dashboard app, under Coaching, in "Paste your AI\'s plan". The dashboard '
        'checks the plan against these facts: it either shows the plan, or gives you a message to paste back to your AI '
        'so it can fix it.', '',
        '## Instructions for the AI coach', '', plans.rules(items), '',
        '## EVIDENCE', '', evidence, '',
        '## Books', '', shelf['text'], '',
        '## Your answer', '', plans.answer(name, items), ''])
    got = {'name': name, 'stamp': when, 'length': length, 'text': text, 'pack': pack, 'facts': evidence, 'books': shelf}
    _made[(os.path.abspath(build), length)] = (sig, got)
    return dict(got)


def brief(build, length=LENGTH, root=None):
    """The brief as one Markdown string."""
    return make(build, length, root)['text']


def _put(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    part = path + '.part'
    with open(part, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    os.replace(part, path)


def latest(root, build, keep=False, length=LENGTH):
    """The brief for the data as it is now, at that length, in the workspace at root. keep=True writes it, with the
    facts it gives, to export/coaching. Returns {'name', 'file', 'stamp', 'length', 'saved', 'new', 'text', 'words',
    'kb', 'books'}: saved is whether the file is there now, new whether this call wrote a file that was not there,
    books {'mode', 'books', 'passages'}: how the brief brings in the player's books (how many, how many passages)."""
    got = make(build, length, root)
    shelf = got['books']
    folder = os.path.join(root, FOLDER)
    path = os.path.join(folder, got['name'] + '.md')
    new = False
    if keep:
        new = not os.path.isfile(path)
        _put(os.path.join(folder, got['name'] + '.json'),
             json.dumps({'brief': got['name'], 'stamp': got['stamp'], 'length': length, 'made_by': __version__,
                         'pack': got['pack'], 'facts': got['facts'], 'books': shelf['mode'], 'sources': shelf['sources'],
                         'passages': shelf['passages']}, ensure_ascii=False))
        _put(path, got['text'])
    text = got['text']
    return {'name': got['name'], 'file': os.path.abspath(path), 'stamp': got['stamp'], 'length': length,
            'saved': os.path.isfile(path), 'new': new, 'text': text, 'words': len(text.split()),
            'kb': max(1, round(len(text.encode('utf-8')) / 1024)),
            'books': {'mode': shelf['mode'], 'books': shelf['books'], 'passages': len(shelf['sources'] or [])}}


def sizes(root, build):
    """How many words each length is for the data as it is now: {length: words}. Nothing is written."""
    return {n: len(make(build, n, root)['text'].split()) for n in LENGTHS}


def kept(root, name=None):
    """A kept brief's facts ({'brief', 'stamp', 'length', 'pack', 'facts', 'books', 'sources', 'passages'}; briefs
    kept before books came have no 'books' and no 'passages'): the one named, else the newest kept (by the data it is
    about, then the time it was written). None when there is none."""
    folder = os.path.join(root, FOLDER)
    if name is not None:
        name = str(name).strip()
        if not NAME.match(name):
            return None
        names = [name]
    else:
        try:
            names = [n[:-5] for n in os.listdir(folder) if n.endswith('.json') and NAME.match(n[:-5])]
        except OSError:
            return None

        def newest(n):
            try:
                return NAME.match(n).group(1), os.path.getmtime(os.path.join(folder, n + '.json'))
            except OSError:
                return NAME.match(n).group(1), 0
        names = sorted(names, key=newest, reverse=True)[:1]
    for n in names:
        try:
            with open(os.path.join(folder, n + '.json'), encoding='utf-8') as f:
                got = json.load(f)
        except (OSError, ValueError):
            continue
        if isinstance(got, dict) and isinstance(got.get('pack'), dict) and isinstance(got.get('facts'), str):
            return got
    return None
