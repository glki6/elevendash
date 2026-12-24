"""Take account, people and location data out of a game log, so a copy can be shown to someone (a bug report, 11hero).

Eleven's logs hold your Eleven and Meta account tokens, platform user ids and names, the names and ids of people you
played online, your location and country, network addresses and the headset's device id.

What a copy keeps (keep=):

- 'dashboard' (the default): only what elevendash reads: the ball contacts, scores, match starts and ends, the AI
  level and your paddle hand. The online server messages it reads are rewritten to the numbers it uses (both ratings
  and what the match is worth), with each player id replaced by a stand-in number, the same one all through the file.
  Every other line is left out. Such a copy builds the same match data as the log, and has nothing else in it.
- 'game' (`elevendash redact --game`): that, and every line about play: the game logic, ball physics, the AI,
  tracking, the room, the serve and the score, and the ball machine (GAME_CHANNELS, GAME_WORDS). Account, network,
  download, voice and other players' lines are left out. For analysis in other tools.
- 'full' (`elevendash redact --full`): every line, for a problem with lines elevendash does not read yet. The
  UserCommunication blocks are dropped, as 11hero does before an upload. A game update can add fields this does not
  know: read a full copy before you share it.

Every line kept (but the rewritten server messages) then has the value of every field known to hold one of those kinds
of data turned into REDACTED, then any of those values that turn up anywhere else in the text, then tokens in links
and headers, e-mail and network addresses. The values found are looked for again at the end: `left` counts the ones
still in the text (should be 0).
"""
import re

# Field names whose values identify you, other people, where you are, or your accounts and devices (any case)
FIELDS = (
    # account secrets
    'AuthToken', 'PlatformAccessToken', 'Token', 'AccessToken', 'SessionToken', 'RefreshToken', 'ReplayToken', 'IdToken',
    'access_token', 'refresh_token', 'id_token', 'auth_token', 'session_token', 'ShareCode', 'ArchiveKey', 'Password',
    'Secret', 'ApiKey', 'api_key',
    # account and player ids, yours and other people's
    'UserId', 'user_id', 'PlatformUserId', 'PlatformId', 'OldPlatformId', 'NewPlatformId', 'HomeUserId', 'AwayUserId',
    'HostId', 'OwnerId', 'PlayerIds', 'EditorId', 'MatchId', 'userConnectionId', 'RelayConnectionId', 'OculusId',
    'oculus_id', 'MetaId', 'AccountId', 'account_id',
    # names and contact, yours and other people's
    'Username', 'user_name', 'PlatformUserName', 'PlatformPublicName', 'CensoredUserName', 'censoredName',
    'PlayerNames', 'DisplayName', 'display_name', 'Email', 'EmailAddress', 'e_mail', 'Phone',
    # where you are and how you connect
    'Latitude', 'Longitude', 'CountryCode', 'Country', 'City', 'Region', 'PostalCode', 'ZipCode', 'TimeZone',
    'LocalIP', 'ServerIP', 'CustomServerIP', 'IPAddress', 'Address', 'MacAddress',
    # the headset
    'DeviceId', 'device_id', 'SerialNumber', 'serial_number', 'HardwareId',
    # fields with scrambled names whose values the game keeps to itself
    'JUCIDK', 'PIPUOJ', 'RUIDAS',
)
MARK = 'REDACTED'
_KEYS = '|'.join(FIELDS)
# A value: a string as plain JSON, or as JSON inside a JSON string (quotes escaped, and an escaped quote inside it
# written \\\"), a number, a list, or an object without objects inside.
_PLAIN = r'"(?:[^"\\]|\\.)*"'
_ESC = r'\\"(?:\\\\\\.|[^"\\]|\\(?!"))*\\"'
# The key's opening quote must not follow a letter or digit. The match starts at that quote (a backslash before it
# stays where it is), so re can skip from quote to quote instead of trying every character: about 9 times faster
# than starting with the lookbehind.
FIELD = re.compile(r'("(?<!\w")(?:' + _KEYS + r')\\?"\s*:\s*)'
                   r'(' + _ESC + '|' + _PLAIN + r'|-?\d[\d.eE+-]*|\[[^\]]*\]|\{[^{}]*\})', re.I)
# key=value and key: value outside JSON (a URL's query, a header, a printed setting): any word followed by = or :,
# then _pairs() keeps the ones whose word is a field name. Trying every field name at every character, as one
# case-blind pattern, was the slowest step of all.
PAIR = re.compile(r'(?<![\w"])((?P<key>[A-Za-z_]+)\s*[=:]\s*)(?!\s*["\[{\\])(?P<value>[^\s,;&"\'<>)\]}]+)')
_NAMES = {k.lower() for k in FIELDS}
BEARER = re.compile(r'(?i)(\bBearer\s+)[\w.~+/=-]{8,}')
JWT = re.compile(r'eyJ(?<!\weyJ)[\w-]{4,}\.[\w-]{4,}\.[\w-]{4,}')     # \beyJ..., starting at "eyJ" (faster)
EMAIL = re.compile(r'[\w.+-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)+')
IPV4 = re.compile(r'\d(?<![\d.]\d)\d{0,2}\.(?:\d{1,3}\.){2}\d{1,3}(?![\d.])')   # not after a digit or a point
IPV6 = re.compile(r'(?<![\w:.])(?:(?:[0-9a-f]{1,4}:){7}[0-9a-f]{1,4}'
                  r'|(?=[0-9a-f:]*[0-9a-f])(?:[0-9a-f]{1,4}(?::[0-9a-f]{1,4})*)?::(?:[0-9a-f]{1,4}(?::[0-9a-f]{1,4})*)?)'
                  r'(?![\w:])', re.I)
HEAD = re.compile(r'^\[\d+/\d+/\d+ [\d:]+\](?:\[-?\d+,-?\d+\])?')     # a log entry's first line: [date time][ms,frame]
QUOTED = re.compile(r'\\?"((?:\\\\\\.|[^"\\]|\\(?!"))*)\\?"')
# words elevendash reads; a value that is one of them is only removed from its own field, never from the whole text
KEEP = {'toss', 'table', 'floor', 'paddle', 'player', 'match', 'score', 'settings', 'right', 'left', 'true', 'false',
        'null', 'none', 'ai', 'a', 'b', 'net', 'ball', 'balla', 'ballb', 'hit', 'hita', 'hitb', 'tossa', 'tossb',
        'tablea', 'tableb', 'tableside', 'continue', 'let', 'reset', 'round', 'side', 'position', 'velocity',
        'rotationrate', 'gametime', 'game', 'gamescore', 'updating', 'from', 'to', 'adding', 'local', 'response',
        'difficulty', 'chosen', 'next', 'against', 'single', 'starting', 'running', 'elo', 'online', 'ranked',
        'mymatch', 'mycollision', 'dynamic', 'collision', 'opponent', 'received', 'pos', 'vel', 'rrate', 'user', 'id',
        'earth',        # the country of a player who set none (game version 0.477)
        MARK.lower()}

# The entries elevendash reads (extract.py): an entry whose first line holds one of these is kept by default
READ = ('MyCollision:', 'from opponent: pos:', 'Dynamic Collision...', 'postCollisionState:', '"paddleHand":"',
        'Difficulty:', 'Difficulty level:', 'against AI', 'MoveUserIntoPosition(TableSide', 'Setting StrictServingRules from',
        '[matchRunning] from [', 'adding a round', 'Local Response:', 'updating gameScore side')
BLOCK_KEYS = ('pongGameCollisionType', 'position', 'velocity', 'rotationRate', 'gameTime', 'relativeSender')
# the online server messages: what extract.py takes from them
SELF = re.compile(r'"user":\{"Id":"(\d+)"')
SNAPSHOT = re.compile(r'"PlayerIds":\[([^\]]*)\],"PlayerELOs":\[([^\]]*)\]')
STAKES = ('HomeUserId', 'AwayUserId', 'winnerELODiffIfHomeWins', 'winnerELODiffIfAwayWins', 'loserELODiffIfHomeWins',
          'loserELODiffifAwayWins')
STAND_IN = 900000001        # the first stand-in player id (one that is in the log is skipped)

KEEPS = ('dashboard', 'game', 'full')
# keep='game': an entry is about play when its channel (the first one or two [tags] after the date) is one of these,
# or it is a plain [Info] entry holding one of GAME_WORDS and none of NET_WORDS (that channel mixes the serve and the
# score with networking, downloads, voice and memory lines; 'server' and 'service' are not the serve)
GAME_CHANNELS = ('GameLogic', 'Physics', 'AIAnimation', 'MPMatch', 'Fun.Timing', 'RoomPosition', 'Replay',
                 'Activity', 'Info][AI', 'Info][Paddle Manager', 'Error][TRACKING')
GAME_WORDS = ('serv', 'score', 'ball', 'aistatemachine', 'game state', 'recenter', 'launcher', 'paddle', 'match',
              'point', 'toss')
NET_WORDS = ('http', 'server', 'service', 'download')
_TAG = re.compile(r' ?\[([A-Za-z][\w\-. ]{0,40})\]')


def _channel(first):
    """The first one or two [tags] after an entry's date and time, joined as 'Info][AI'; '' if none."""
    h = HEAD.match(first)
    rest, tags = first[h.end():] if h else first, []
    while len(tags) < 2:
        m = _TAG.match(rest)
        if not m:
            break
        tags.append(m.group(1))
        rest = rest[m.end():]
    return ']['.join(tags)


def _about_play(first):
    """An entry (by its first line) that keep='game' keeps whole."""
    ch = _channel(first)
    if ch == 'Info':
        low = first.lower()
        return any(w in low for w in GAME_WORDS) and not any(w in low for w in NET_WORDS)
    if ch.startswith('Activity]['):            # its start-up timings
        return False
    return any(ch == c or ch.startswith(c + ']') or (c in ('Physics', 'AIAnimation') and ch.startswith(c))
               for c in GAME_CHANNELS)


def _values(raw):
    """The values held by one matched field value: the string, each string in a list or object, or a long number."""
    if raw[:1] in '[{':
        return QUOTED.findall(raw) + re.findall(r'(?<![\w.])\d{6,}(?![\w.])', raw)
    if raw.lstrip('-')[:1].isdigit():
        return [raw] if len(re.sub(r'\D', '', raw)) >= 6 else []
    return [v.replace('\\\\\\"', '"').replace('\\"', '"') for v in QUOTED.findall(raw)]


def _kind(v):
    """'number', 'word' (shorter than 5) or 'text': how a found value is looked for (see _pattern)."""
    if v.lstrip('-').replace('.', '').isdigit():
        return 'number'
    return 'word' if len(v) < 5 else 'text'


def _pattern(v):
    """How a found value is looked for in the text: a number only where it stands alone, not as digits inside a
    longer number (a time, a coordinate); a short word only as a whole word."""
    kind = _kind(v)
    if kind == 'number':
        return re.compile(r'(?<![\d.])' + re.escape(v) + r'(?![\d.])')
    if kind == 'word':
        return re.compile(r'(?<![\w])' + re.escape(v) + r'(?![\w])')
    return re.compile(re.escape(v))


def _digit_or_point(c):
    return c == '.' or c.isdecimal()            # [\d.]; '' (the start or end of the text) is neither


def _letter(c):
    return c == '_' or c.isalnum()              # \w


def _hits(text, v):
    """Where _pattern(v) matches in text: start offsets, left to right, not overlapping. Found with str.find, which
    is many times faster than the pattern (its lookbehind keeps re from skipping ahead)."""
    kind, n, pos = _kind(v), len(v), 0
    while True:
        j = text.find(v, pos)
        if j < 0:
            return
        before, after = text[j - 1:j], text[j + n:j + n + 1]
        if kind == 'number':
            ok = not _digit_or_point(before) and not _digit_or_point(after)
        elif kind == 'word':
            ok = not _letter(before) and not _letter(after)
        else:
            ok = True
        if ok:
            yield j
            pos = j + n
        else:
            pos = j + 1


def _mention(text, v):
    """_pattern(v).subn(MARK, text), done with _hits."""
    out, last, n = [], 0, 0
    for j in _hits(text, v):
        out += (text[last:j], MARK)
        last = j + len(v)
        n += 1
    if not n:
        return text, 0
    out.append(text[last:])
    return ''.join(out), n


def _pairs(text):
    """The PAIR matches whose word is a field name (any case), left to right as finditer would give them."""
    pos = 0
    while True:
        m = PAIR.search(text, pos)
        if not m:
            return
        if m.group('key').lower() in _NAMES:
            yield m
            pos = m.end()
        else:
            pos = m.end('key')          # a field name could still start after this word's = or :


def _by_line(text, test, rx, to):
    """rx.subn(to, text) for a pattern that never reaches past a line end, run only on the lines that pass test
    (the ones that can hold a match): much faster than running it over every line."""
    lines = text.split('\n')
    n = 0
    for i, line in enumerate(lines):
        if test(line):
            lines[i], k = rx.subn(to, line)
            n += k
    return '\n'.join(lines), n


def _worth(v):
    """A value worth looking for elsewhere: a word of two letters or more that is not one elevendash reads, or a
    number of six digits or more (shorter numbers are everywhere: times, scores, coordinates)."""
    d = v.lstrip('-')
    if d.replace('.', '').isdigit():
        return d.isdigit() and len(d) >= 6
    return len(v) >= 2 and v.lower() not in KEEP and v != MARK


def _found(text):
    """Every value the known fields hold, in any form, anywhere in the text."""
    got = set()
    for m in FIELD.finditer(text):
        got.update(v for v in _values(m.group(2)) if v)
    for m in _pairs(text):
        got.add(m.group('value'))
    return got


def _scrub(text, found):
    """The full way: fields, then their values anywhere, then links, headers, e-mail and network addresses."""
    n = {'fields': 0, 'mentions': 0, 'addresses': 0}

    def field(m):
        raw = m.group(2)
        q = '\\"' if raw.startswith('\\"') else '"'
        return m.group(1) + q + MARK + q

    text, n['fields'] = FIELD.subn(field, text)
    out, last = [], 0
    for m in _pairs(text):
        out += (text[last:m.start()], m.group(1), MARK)
        last = m.end()
        n['fields'] += 1
    text = ''.join(out) + text[last:]
    for v in sorted(filter(_worth, found), key=len, reverse=True):
        text, k = _mention(text, v)
        n['mentions'] += k
    if 'bearer' in text.lower():
        text, k = BEARER.subn(r'\g<1>' + MARK, text)
        n['mentions'] += k
    text, k = JWT.subn(MARK, text)
    n['mentions'] += k
    if '@' in text:
        text, k = _by_line(text, lambda line: '@' in line, EMAIL, MARK)
        n['mentions'] += k
    text, k = IPV4.subn('0.0.0.0', text)
    n['addresses'] += k
    # a written-out IPv6 address has 7 colons, a shortened one "::"
    text, k = _by_line(text, lambda line: '::' in line or line.count(':') >= 7, IPV6, '::')
    n['addresses'] += k
    return text, n


def _entries(lines):
    """The log as entries: a first line (with its date and time) and the lines that follow it, up to the next."""
    cur = None
    for line in lines:
        if HEAD.match(line):
            if cur:
                yield cur
            cur = [line]
        elif cur is not None:
            cur.append(line)
        else:
            yield [line]                    # before the first entry: on its own, never a first line
    if cur:
        yield cur


def _online(head, line, ids, avoid):
    """A server message reduced to what extract.py reads from it, with stand-in player ids; None if nothing."""
    text = line.replace('\\', '')

    def sid(v):
        if v not in ids:
            k = STAND_IN + len(ids)
            while str(k) in avoid or str(k) in ids.values():
                k += 1
            ids[v] = str(k)
        return ids[v]

    parts = []
    m = SELF.search(text)
    if m:
        parts.append(f'"user":{{"Id":"{sid(m[1])}"}}')
    m = SNAPSHOT.search(text)
    if m:
        pids, elos = re.findall(r'\d+', m[1]), re.findall(r'-?\d+', m[2])
        if len(pids) == len(elos) == 2:
            parts.append(f'"PlayerIds":[{",".join(sid(p) for p in pids)}],"PlayerELOs":[{",".join(elos)}],'
                         f'"Ranked":"{"True" if chr(34) + "Ranked" + chr(34) + ":" + chr(34) + "True" in text else "False"}"')
    if '"winnerELODiffIfHomeWins"' in text:
        got = {k: re.search('"' + k + r'":"?(-?\d+)', text) for k in STAKES + ('Winner',)}
        if all(got.values()):
            vals = {k: (sid(v[1]) if k.endswith('UserId') else v[1]) for k, v in got.items()}
            parts.append(','.join(f'"{k}":"{v}"' for k, v in vals.items()))
    if not parts:
        return None
    return head + ' [elevendash: a server message, reduced to what elevendash reads; ELO] {' + ','.join(parts) + '}'


def redact(text, full=False, keep=None):
    """Returns (redacted text, counts). keep: 'dashboard' (the default), 'game' or 'full' (full=True is the same as
    keep='full'). counts: fields, mentions (the same values found elsewhere, and tokens, e-mail addresses), addresses
    (network), dropped (lines left out), and left (values still in the text afterwards: should be 0)."""
    keep = keep or ('full' if full else 'dashboard')
    if keep not in KEEPS:
        raise ValueError('keep must be one of ' + ', '.join(KEEPS))
    crlf = '\r\n' in text       # a log can mix both line ends (a copy with lines added): work in one, write the other back
    nl = '\n'
    text = text.replace('\r\n', nl)
    lines = text.split(nl)
    found = _found(text)
    if keep == 'full':
        out, skip, dropped = [], False, 0
        for line in lines:
            if HEAD.match(line):
                skip = 'UserCommunication' in line
            if skip:
                dropped += 1
            else:
                out.append(line)
        result, n = _scrub(nl.join(out), found)
        n['dropped'] = dropped
    else:
        out, ids, dropped, kept_online = [], {}, 0, set()
        # extract.py looks at every line, the ones inside a long message too (the game prints some JSON over many
        # lines, and some messages carry no date of their own): a line it takes something from is kept or rewritten
        # under the date and time of the entry it is in, which is what extract.py has in hand when it reads it.
        # keep='game' also keeps every line of an entry about play, as it is (then scrubbed like the rest).
        for entry in _entries(lines):
            first = entry[0]
            h = HEAD.match(first)
            head = h.group(0) if h else ''
            collision = 'MyCollision:' in first
            play = keep == 'game' and bool(h) and _about_play(first)
            for i, line in enumerate(entry):
                if 'ELO' in line:
                    reduced = _online(head, line, ids, found)
                    if reduced:
                        kept_online.add(len(out))
                        out.append(reduced)
                    elif play:
                        out.append(line)
                    else:
                        dropped += 1
                elif play:
                    out.append(line)
                elif '"paddleHand":"' in line:
                    hand = line.split('"paddleHand":"')[1][:1].upper()
                    out.append(head + ' [Settings] Paddle settings loaded: {"paddleHand":"' + ('Left' if hand == 'L' else 'Right') + '"}')
                elif 'application version -- ' in line:
                    said = re.search(r'application version -- (\d[\w.]*)', line)
                    out.append(head + 'Beginning of log -- application version -- ' + (said[1] if said else ''))
                elif '"useLegacyAI":"' in line:
                    legacy = line.split('"useLegacyAI":"')[1][:1].upper() == 'T'
                    out.append(head + ' [Settings] AI settings loaded: {"useLegacyAI":"' + str(legacy) + '"}')
                elif i == 0:
                    if h and any(k in line for k in READ):
                        out.append(line)
                    else:
                        dropped += 1
                else:
                    key, _, val = line.strip().partition(':')
                    if collision and line.startswith('\t') and key in BLOCK_KEYS:
                        if key == 'relativeSender':
                            val = ' Ball' + (val.strip()[-1:] if val.strip()[-1:] in ('A', 'B') else '')
                        out.append('\t' + key + ':' + val)
                    else:
                        dropped += 1
        # the reduced server messages are made only of numbers and stand-ins; everything else gets the full scrub too
        rest = [l for i, l in enumerate(out) if i not in kept_online]
        scrubbed, n = _scrub(nl.join(rest), found)
        it = iter(scrubbed.split(nl))
        result = nl.join(out[i] if i in kept_online else next(it) for i in range(len(out)))
        if out:
            result += nl
        n['dropped'] = dropped
    n['left'] = sum(1 for v in filter(_worth, found) if next(_hits(result, v), None) is not None)
    n['kept'] = len(result.split(nl)) - (1 if result.endswith(nl) else 0)
    return (result.replace(nl, '\r\n') if crlf else result), n


def redact_file(src, dst, full=False, keep=None):
    """Write a redacted copy of the log src to dst (never over src). Returns the counts from redact()."""
    import os
    from .logstore import open_text
    if os.path.abspath(src) == os.path.abspath(dst):
        raise ValueError('write the redacted copy to a new file, not over the log')
    with open_text(src, errors='surrogateescape', newline='') as f:      # a log kept compressed (.log.xz) too
        text = f.read()
    text, counts = redact(text, full=full, keep=keep)
    with open(dst, 'w', encoding='utf-8', errors='surrogateescape', newline='') as f:
        f.write(text)
    return counts


# The note that goes in an export, in the language picked
WHAT = {
    'en': {'dashboard': 'only what Eleven Dashboard reads (ball contacts, scores, match starts and ends, the game\'s version, which AI and its level, '
                        'your paddle hand, and ratings with stand-in player ids)',
           'game': 'every line about play (the game logic, ball physics, the AI, tracking, the room, the serve and the '
                   'score, the ball machine); account, network, voice and other players\' lines left out',
           'full': 'every line but the messages between players\' headsets, with the values below still taken out'},
    'zh': {'dashboard': '只有 Eleven Dashboard 會讀的內容（擊球、比分、比賽開始與結束、AI 等級、你的持拍手，以及玩家編號換成代替號碼的積分）',
           'game': '所有跟比賽有關的行（遊戲邏輯、球的物理、AI、追蹤、房間、發球與比分、發球機）；帳號、網路、語音和其他玩家的行都已拿掉',
           'full': '除了玩家頭戴裝置之間的訊息以外的每一行，下面那些內容一樣拿掉'},
}
NOTE = {
    'en': 'Eleven Table Tennis game logs: {n}, exported by Eleven Dashboard {version} on {date}.\n\n'
          'What they keep: {what}.\n\n'
          'Account tokens, the names and ids of players, places and network addresses are taken out: replaced by '
          'REDACTED, or by stand-in numbers for player ids.\n\n'
          'To see them in Eleven Dashboard: unzip this file, then press From files… (behind the gear) and pick the '
          '.log files.\n',
    'zh': 'Eleven Table Tennis 遊戲記錄：{n} 個，由 Eleven Dashboard {version} 於 {date} 匯出。\n\n'
          '保留的內容：{what}。\n\n'
          '帳號權杖、玩家的名稱與編號、地點和網路位址都已拿掉：換成 REDACTED，玩家編號則換成代替的號碼。\n\n'
          '要在 Eleven Dashboard 中查看：先解壓縮這個檔案，再按「從檔案匯入…」（在齒輪後面），選取那些 .log 檔。\n',
}


def export_logs(logs_dir, out_dir, keep='game', names=None, say=print, lang='en'):
    """A zip in out_dir of the logs named (default: every log), each redacted as keep says and under its own name, so
    another tool, or someone's Eleven Dashboard (From files…), can read them, with a note on what they keep. Stops and
    writes nothing if a value that should be gone is still in a copy. Never overwrites a file.
    Returns (path, {'logs', 'lines', 'bytes'}): bytes is the size of the zip."""
    import datetime
    import os
    import zipfile
    from . import __version__, logstore
    if keep not in KEEPS:
        raise ValueError('keep must be one of ' + ', '.join(KEEPS))
    have = logstore.files(logs_dir)
    pick = list(have) if names is None else list(dict.fromkeys(names))
    for name in pick:
        if name not in have:
            raise ValueError(f'there is no log called {name}')
    if not pick:
        raise ValueError('there are no logs to export yet')
    lang = lang if lang in NOTE else 'en'
    os.makedirs(out_dir, exist_ok=True)
    now = datetime.datetime.now()
    base = os.path.join(out_dir, f'eleven-logs-{keep}-{now:%Y-%m-%d-%H%M}')
    path, k = base + '.zip', 2
    while os.path.exists(path):
        path, k = f'{base}-{k}.zip', k + 1
    part = path + '.part'
    lines = 0
    try:
        with zipfile.ZipFile(part, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            for i, name in enumerate(pick, 1):
                say(f'  {i}/{len(pick)} {name}')
                with logstore.open_text(have[name], errors='surrogateescape', newline='') as f:
                    text = f.read()
                text, n = redact(text, keep=keep)
                if n['left']:
                    raise ValueError(f'something that should have been taken out is still in the copy of {name}, so '
                                     'nothing was exported. Please report it (Report for a bug…)')
                z.writestr(name, text.encode('utf-8', 'surrogateescape'))
                lines += n['kept']
            note = NOTE[lang].format(n=len(pick), version=__version__, date=f'{now:%Y-%m-%d %H:%M}', what=WHAT[lang][keep])
            z.writestr('README.txt', note.replace('\n', '\r\n').encode('utf-8'))
        os.replace(part, path)
    except BaseException:
        try:
            os.remove(part)
        except OSError:
            pass
        raise
    return path, {'logs': len(pick), 'lines': lines, 'bytes': os.path.getsize(path)}
