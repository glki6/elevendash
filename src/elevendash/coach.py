"""A short coaching brief for other tools: one Markdown file that a coach, or a local AI model, can read in one go.

Written from the built data, never from the logs, like Export: match data only (no log lines, tokens, account details
or names). It holds the player in a few lines, the training plan with each item's numbers, why, drill and ball machine
settings (items already working get their numbers only, as on the page), the findings, the recent sessions, the last
session's notes, and what the terms mean. About 1,500 words, so it fits a small model's context with room to spare. In
English or Traditional Chinese, from the texts the page shows.

Each brief is kept: save() writes export/coaching/coaching-<date>-<time>.md (…-zh.md in Chinese), named after the end
of the newest match in the data, not the time it is written. New matches make a new brief; with none since, the brief
already there is the one, read back and not written again. The brief names that same time inside, so the same data
gives the same text.
"""
import json
import os
from datetime import datetime, timedelta

from . import __version__

LANGS = ('en', 'zh')
FOLDER = os.path.join('export', 'coaching')  # in the workspace: one brief per data, never overwritten
PLAN_ON = 0.15      # builddata: an item is on the plan when closing its gap is worth this many points a match or more
SESSIONS = 5        # rows in each sessions table

# the brief's own words in Traditional Chinese; labels the page already has come from web/zh-Hant.json
ZH = {
    '# Table tennis coaching brief': '# 桌球教練簡報',
    "From the player's own Eleven Table Tennis (VR) game logs, up to the match that ended {1}. Made by Eleven Dashboard {0}. Match data only: no names, accounts or log lines. The texts speak to the player as \"you\". \"The AI\" is the game's computer opponent. Percentages are of the tries given in brackets.":
        '取自球員自己的 Eleven Table Tennis（VR）遊戲記錄，到 {1} 結束的那場比賽為止。由 Eleven 儀表板 {0} 產生。只有比賽資料：沒有名字、帳號或記錄原文。文中的「你」就是球員。「AI」是遊戲的電腦對手。百分比的分母是括號內的次數。',
    '## The player': '## 球員',
    'Plays right-handed.': '右手持拍。',
    'Plays left-handed.': '左手持拍。',
    'Mostly against the AI at {0}: {1} matches from {2} to {3}.': '主要對 AI 的{0}：{2} 至 {3} 共 {1} 場。',
    'All AI matches: won {0} of {1} ({2}); points won {3} of {4}.': '所有對 AI 的比賽：{1} 場贏 {0} 場（{2}）；得分 {3}（共 {4} 分）。',
    'At {0}: won {1} of {2} ({3}); points won {4} of {5}.': '在{0}：{2} 場贏 {1} 場（{3}）；得分 {4}（共 {5} 分）。',
    'Online: won {0} of {1} ({2}); points won {3} of {4}.': '線上：{1} 場贏 {0} 場（{2}）；得分 {3}（共 {4} 分）。',
    'Rating now {0}.': '目前積分 {0}。',
    '## Training plan': '## 訓練計畫',
    '## Training plan, online': '## 訓練計畫（線上）',
    'At {0}, from the last {1} sessions ({2} to {3}, {4} points). In order of what closing the gap is worth.':
        '在{0}，取自最近 {1} 節（{2} 至 {3}，共 {4} 分）。依縮小差距的價值排序。',
    'From the last {0} online sessions ({1} to {2}, {3} points). In order of what closing the gap is worth.':
        '取自最近 {0} 節線上比賽（{1} 至 {2}，共 {3} 分）。依縮小差距的價值排序。',
    'now {0} ({1} tries)': '目前 {0}（{1} 次）',
    'target {0}': '目標 {0}',
    'before {0}': '之前 {0}',
    'all matches at this level {0}': '此等級全部比賽 {0}',
    'On the plan: worth about {0} points a match.': '在計畫中：每場約值 {0} 分。',
    'Close to the target: keep it up.': '接近目標：保持下去。',
    'Why': '原因',
    'Drill': '練習',
    "Eleven's ball machine, one preset per line (advanced settings; ± goes in the Spread tab; settings not given stay at 0):":
        'Eleven 發球機，每行一個預設（進階設定；± 填在「Spread」分頁；未列出的設定保持 0）：',
    '{0}, {1} of these balls': '{0}，佔這些球的 {1}',
    'position x {0}, y {1}, z {2} m': '位置 x {0}、y {1}、z {2} m',
    'horizontal {0}°, vertical {1}°': '水平 {0}°、垂直 {1}°',
    'top/bottom spin {0} r/s': '上旋／下旋 {0} r/s',
    'left/right spin {0} r/s': '左右側旋 {0} r/s',
    'speed {0} m/s': '速度 {0} m/s',
    'seconds per launch {0}': '每球發射間隔 {0} 秒',
    '## What the numbers say': '## 數據顯示',
    '## What the numbers say, online': '## 數據顯示（線上）',
    'At {0}, {1} matches from {2} to {3}.': '在{0}，{2} 至 {3} 共 {1} 場。',
    '{0} matches online from {1} to {2}.': '{1} 至 {2} 共 {0} 場線上比賽。',
    '(no clear difference)': '（沒有明顯差別）',
    '## Recent sessions': '## 最近幾節',
    '## Recent sessions, online': '## 最近幾節（線上）',
    'Session': '節',
    'Date': '日期',
    'Level': '等級',
    'Matches won': '贏的場數',
    'Points won': '得分率',
    'On your serve': '自己發球時',
    "On the AI's serve": 'AI 發球時',
    "On your opponent's serve": '對手發球時',
    'Returns landed': '接發球上桌',
    'Rally shots landed': '相持球上桌',
    'Shots a point': '每分板數',
    '## Last session': '## 最近一節',
    'Session {0}, {1}, {2} to {3}, against the AI at {4}.': '第 {0} 節，{1}，{2} 至 {3}，對 AI 的{4}。',
    'Session {0}, {1}, {2} to {3}, online.': '第 {0} 節，{1}，{2} 至 {3}，線上。',
    '## Terms': '## 用語',
    'TERMS': (
        '- 上桌：球落在對方的半台。\n'
        '- 接發球：對方發球後你的第一板。相持球：發球和接發球之後的每一板。\n'
        '- 第三板：你發球後、對方接發球後的那一板；「打到第三板」的分是至少有三板的分。\n'
        '- 旋轉：上旋、弱旋、下旋，依遊戲記錄的球的旋轉。快球：出拍 10 m/s 或以上。\n'
        '- 目標：最近這幾場中較好的比賽能達到的數字（每場的數字按機率拉向平均，再取四分之一場次能達到的值）。\n'
        '- 價值：每場的次數 × 目前與目標的差距 × 多一次成功值多少分；是排序，不是保證。\n'
        '- 發球機：Eleven 自己的發球機。每球發射間隔已扣掉發球機自己多出的約 0.2 秒。'),
}
TERMS_EN = (
    '- Landed: the ball bounced on the far half.\n'
    '- Return: your first shot after the other side serves. Rally shots: every shot after the serve and the return.\n'
    '- Third shot: your shot after your serve and their return; points that reach a third shot have three shots or more.\n'
    "- Spin: topspin, little spin or backspin, from the ball's spin as the game logs it. Fast: 10 m/s or more off the bat.\n"
    "- Target: what the player's better recent matches reach (each match's number pulled toward the average by as much "
    'as chance explains, then the number a quarter of those matches reach).\n'
    '- Worth: tries a match × the gap between now and the target × what one more success has been worth in points. A '
    'ranking, not a promise.\n'
    "- Ball machine: Eleven's own. Seconds per launch already allows for the 0.2 s the machine adds by itself.")
KIND = {'topspin': 'Topspin', 'little spin': 'Little spin', 'backspin': 'Backspin'}


def _page_zh():
    try:
        with open(os.path.join(os.path.dirname(__file__), 'web', 'zh-Hant.json'), encoding='utf-8') as f:
            return json.load(f).get('script', {})
    except (OSError, ValueError):
        return {}


def _rows(build, name):
    try:
        with open(os.path.join(build, name + '.json'), encoding='utf-8') as f:
            return json.load(f)['rows']
    except (FileNotFoundError, KeyError, ValueError):
        return []


def _num(v, nd=1):
    return '–' if v is None else f'{v:.{nd}f}'.replace('-', '−')


def _pct(v):
    return '–' if v is None else f'{v:.1f}%'


def _pm(v, s, nd):
    return _num(v, nd) + ('' if not s else f' ±{abs(s):.{nd}f}')


class _Brief:
    def __init__(self, build, lang):
        self.build, self.zh = build, lang == 'zh'
        self.page = _page_zh() if self.zh else {}
        self.colon = '：' if self.zh else ': '
        self.lines = []

    def t(self, s, *args):
        s = (ZH.get(s) or self.page.get(s) or s) if self.zh else s
        return s.format(*args) if args else s

    def tx(self, r, f):
        return (r.get(f + '_zh') if self.zh else None) or r.get(f) or ''

    def add(self, *lines):
        self.lines.extend(lines)

    def level(self, finding, level):
        return self.tx(finding, 'levelText') if finding else (f'level {level}' if not self.zh else f'等級 {level}')

    # ---- sections ---------------------------------------------------------------------------------------------
    def player(self, main, summary, summary_h):
        self.add(self.t('## The player'), '')
        hand = (main or {}).get('hand')
        if hand in ('right', 'left'):
            self.add('- ' + self.t('Plays right-handed.' if hand == 'right' else 'Plays left-handed.'))
        if main:
            self.add('- ' + self.t('Mostly against the AI at {0}: {1} matches from {2} to {3}.', self.level(main, main['level']),
                                   main['matches'], main['from'], main['to']))
        a = summary.get('all')
        if a:
            self.add('- ' + self.t('All AI matches: won {0} of {1} ({2}); points won {3} of {4}.', a['wins'], a['matches'],
                                   _pct(a['matchRate']), _pct(a['pointRate']), f"{a['points']:,}"))
        lv = summary.get(f"L{main['level']}") if main else None
        if lv:
            self.add('- ' + self.t('At {0}: won {1} of {2} ({3}); points won {4} of {5}.', self.level(main, main['level']),
                                   lv['wins'], lv['matches'], _pct(lv['matchRate']), _pct(lv['pointRate']), f"{lv['points']:,}"))
        on = summary_h.get('all') or summary.get('online')
        if on and on.get('matches'):
            line = self.t('Online: won {0} of {1} ({2}); points won {3} of {4}.', on['wins'], on['matches'],
                          _pct(on['matchRate']), _pct(on['pointRate']), f"{on['points']:,}")
            if on.get('rating') is not None:
                line += ('' if self.zh else ' ') + self.t('Rating now {0}.', on['rating'])
            self.add('- ' + line)
        self.add('')

    def plan(self, rows, machine, main, online):
        if not rows or all(r['status'] == 'none' for r in rows):    # too few matches for any target: nothing to say yet
            return
        rows = sorted(rows, key=lambda r: r['rank'])
        r0 = rows[0]
        self.add(self.t('## Training plan, online' if online else '## Training plan'), '')
        if online:
            self.add(self.t('From the last {0} online sessions ({1} to {2}, {3} points). In order of what closing the gap is worth.',
                            r0['recentSessions'], r0['recentFrom'], r0['recentTo'], f"{r0['recentPoints']:,}"), '')
        else:
            self.add(self.t('At {0}, from the last {1} sessions ({2} to {3}, {4} points). In order of what closing the gap is worth.',
                            self.level(main, r0['level']), r0['recentSessions'], r0['recentFrom'], r0['recentTo'],
                            f"{r0['recentPoints']:,}"), '')
        for r in rows:
            self.add(f"### {r['rank']}. {self.tx(r, 'title')}", '')
            nums = [self.t('now {0} ({1} tries)', _pct(r['now']), f"{r['nowTries']:,}")]
            if r.get('target') is not None:
                nums.append(self.t('target {0}', _pct(r['target'])))
            if r.get('was') is not None:
                nums.append(self.t('before {0}', _pct(r['was'])))
            if r.get('all') is not None:
                nums.append(self.t('all matches at this level {0}', _pct(r['all'])))
            self.add(f"- {self.tx(r, 'metric')}{self.colon}" + ('，' if self.zh else ', ').join(nums) + ('。' if self.zh else '.'))
            on_plan = r['status'] == 'gap' and (r.get('gain') or 0) >= PLAN_ON
            if r['status'] == 'none':
                self.add('- ' + self.t('Not enough matches yet for a target') + ('。' if self.zh else '.'))
            elif r['status'] == 'reached':
                self.add('- ' + self.t('As good as your better matches') + ('。' if self.zh else '.'))
            elif on_plan:
                self.add('- ' + self.t('On the plan: worth about {0} points a match.', f"+{r['gain']:.2f}"))
            else:
                self.add('- ' + self.t('Close to the target: keep it up.'))
            if not on_plan:         # as on the page: an item already working is its numbers only
                self.add('')
                continue
            self.add(f"- {self.t('Why')}{self.colon}{self.tx(r, 'why')}", f"- {self.t('Drill')}{self.colon}{self.tx(r, 'drill')}")
            ms = sorted((m for m in machine if m['item'] == r['key'] and m.get('level') == r.get('level')), key=lambda m: m['order'])
            if ms:
                self.add('- ' + self.t("Eleven's ball machine, one preset per line (advanced settings; ± goes in the Spread tab; settings not given stay at 0):"))
                side = any(m['lr'] or m['lrSpread'] for m in ms)
                for m in ms:
                    parts = [self.t('{0}, {1} of these balls', self.t(KIND.get(m['kind'], m['kind'])), _pct(m['share'])),
                             self.t('position x {0}, y {1}, z {2} m', _pm(m['x'], m['xSpread'], 2), _pm(m['y'], m['ySpread'], 2),
                                    _pm(m['z'], m['zSpread'], 2)),
                             self.t('horizontal {0}°, vertical {1}°', _pm(m['h'], m['hSpread'], 1), _pm(m['v'], m['vSpread'], 1)),
                             self.t('top/bottom spin {0} r/s', _pm(m['tb'], m['tbSpread'], 1))]
                    if side:
                        parts.append(self.t('left/right spin {0} r/s', _pm(m['lr'], m['lrSpread'], 1)))
                    parts += [self.t('speed {0} m/s', _pm(m['speed'], m['speedSpread'], 2)),
                              self.t('seconds per launch {0}', _num(m['every'], 2))]
                    self.add('  - ' + ('；' if self.zh else '; ').join(parts) + ('。' if self.zh else '.'))
            self.add('')

    def findings(self, rows, online):
        main = next((r for r in rows if r['key'] == 'main'), None)
        rest = sorted((r for r in rows if r['key'] != 'main'), key=lambda r: (r.get('flat', 0), r['rank']))
        if not rest:
            return
        self.add(self.t('## What the numbers say, online' if online else '## What the numbers say'), '')
        if main and online:
            self.add(self.t('{0} matches online from {1} to {2}.', main['matches'], main['from'], main['to']), '')
        elif main:
            self.add(self.t('At {0}, {1} matches from {2} to {3}.', self.level(main, main['level']), main['matches'],
                            main['from'], main['to']), '')
        for r in rest:
            flat = ' ' + self.t('(no clear difference)') if r.get('flat') else ''
            self.add(f"- **{self.tx(r, 'title')}**{flat}{self.colon}{self.tx(r, 'text')}")
        self.add('')

    def sessions(self, rows, online):
        rows = rows[-SESSIONS:]
        if not rows:
            return
        them = "On your opponent's serve" if online else "On the AI's serve"
        cols = ['Session', 'Date'] + ([] if online else ['Level']) + ['Matches won', 'Points won', 'On your serve', them,
                                                                      'Returns landed', 'Rally shots landed', 'Shots a point']
        self.add(self.t('## Recent sessions, online' if online else '## Recent sessions'), '')
        self.add('| ' + ' | '.join(self.t(c) for c in cols) + ' |', '|' + '---|' * len(cols))
        for s in rows:
            cells = [str(s['n']), s['date']] + ([] if online else [str(s['level'])]) + [
                f"{s['wins']}/{s['matches']}", f"{_pct(s['pointRate'])} ({s['points']})", _pct(s.get('servePointRate')),
                _pct(s.get('returnPointRate')), _pct(s.get('returnsLanded')), _pct(s.get('rallyLanded')), _num(s.get('rallyLength'))]
            self.add('| ' + ' | '.join(cells) + ' |')
        self.add('')

    def last_session(self, ai, people):
        played = [x for x in (ai, people) if x['sessions']]
        if not played:
            return
        side = max(played, key=lambda x: x['sessions'][-1]['key'])
        s = side['sessions'][-1]
        notes = [n for n in side['notes'] if n['session'] == s['key']]
        if not notes:
            return
        self.add(self.t('## Last session'), '')
        if side['online']:
            self.add(self.t('Session {0}, {1}, {2} to {3}, online.', s['n'], s['date'], s['start'][:5], s['end'][:5]), '')
        else:
            self.add(self.t('Session {0}, {1}, {2} to {3}, against the AI at {4}.', s['n'], s['date'], s['start'][:5],
                            s['end'][:5], self.level(side['main'], s['level'])), '')
        for n in sorted(notes, key=lambda n: n['rank']):
            self.add('- ' + self.tx(n, 'text'))
        self.add('')


def _ended(day, start, end):
    """When a match (or session) ended: its date and end time, the next day when it ended past midnight."""
    try:
        e = datetime.strptime(f'{day} {end[:5]}', '%Y-%m-%d %H:%M')
        return e + timedelta(days=1) if end[:5] < (start or '00:00')[:5] else e
    except (TypeError, ValueError):
        return None


def stamp(build):
    """When the newest match in the built data ended, as 'YYYY-MM-DD HH:MM' (against the AI or online), or None. It
    names the brief: new matches give a new one."""
    ends = [_ended(m.get('date'), m.get('start'), m.get('end')) for m in _rows(build, 'matches')]
    ends += [_ended(s.get('to') or s.get('date'), None, s.get('end')) for s in _rows(build, 'sessions_h')]
    ends = [e for e in ends if e]
    return max(ends).strftime('%Y-%m-%d %H:%M') if ends else None


def file_name(when, lang='en'):
    """coaching-2026-02-04-2150.md (…-zh.md in Chinese) for the data up to the match that ended at `when`."""
    return 'coaching-' + when.replace(':', '').replace(' ', '-') + ('-zh' if lang == 'zh' else '') + '.md'


def brief(build, lang='en'):
    """The brief as one Markdown string. ValueError when there is no match data yet."""
    if lang not in LANGS:
        raise ValueError(f'lang must be one of {", ".join(LANGS)}')
    summary = {r['key']: r for r in _rows(build, 'summary')}
    summary_h = {r['key']: r for r in _rows(build, 'summary_h')}
    when = stamp(build)
    if (not summary and not summary_h) or not when:
        raise ValueError('there is no match data yet')
    b = _Brief(build, lang)
    findings, findings_h = _rows(build, 'findings'), _rows(build, 'findings_h')
    main = next((r for r in findings if r['key'] == 'main'), None)
    main_h = next((r for r in findings_h if r['key'] == 'main'), None)
    b.add(b.t('# Table tennis coaching brief'), '',
          b.t("From the player's own Eleven Table Tennis (VR) game logs, up to the match that ended {1}. Made by Eleven "
              "Dashboard {0}. Match data only: no names, accounts or log lines. The texts speak to the player as \"you\". "
              "\"The AI\" is the game's computer opponent. Percentages are of the tries given in brackets.",
              __version__, when), '')
    b.player(main, summary, summary_h)
    b.plan(_rows(build, 'plan'), _rows(build, 'plan_machine'), main, False)
    b.findings(findings, False)
    b.sessions(_rows(build, 'sessions'), False)
    b.plan(_rows(build, 'plan_h'), _rows(build, 'plan_machine_h'), main_h, True)
    b.findings(findings_h, True)
    b.sessions(_rows(build, 'sessions_h'), True)
    b.last_session({'online': False, 'main': main, 'sessions': _rows(build, 'sessions'), 'notes': _rows(build, 'session_notes')},
                   {'online': True, 'main': main_h, 'sessions': _rows(build, 'sessions_h'), 'notes': _rows(build, 'session_notes_h')})
    b.add(b.t('## Terms'), '', ZH['TERMS'] if b.zh else TERMS_EN, '')
    return '\n'.join(b.lines)


def write(build, path, lang='en'):
    """Write the brief to the file named (it is replaced if there). Returns {'file', 'words', 'kb'}."""
    text = brief(build, lang)
    _put(path, text)
    return {'file': os.path.abspath(path), 'words': len(text.split()), 'kb': max(1, round(os.path.getsize(path) / 1024))}


def _put(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    part = path + '.part'
    with open(part, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    os.replace(part, path)


def _previous(folder, name, lang):
    """The newest other brief kept in this language, by name, or None."""
    tail = '-zh.md' if lang == 'zh' else '.md'
    try:
        kept = [n for n in os.listdir(folder) if n.startswith('coaching-') and n.endswith(tail) and n != name
                and (lang == 'zh' or not n.endswith('-zh.md')) and n < name]
    except OSError:
        return None
    return max(kept) if kept else None


def latest(root, build, lang='en', keep=False):
    """The brief for the data as it is now, in the workspace at root. If a brief for this data is kept already, that
    file is read back and nothing is written. If not, the brief is made; keep=True writes it as a new file. Returns
    {'name', 'file', 'stamp', 'saved', 'new', 'previous', 'text', 'words', 'kb'}: saved is whether the file is there
    now, new whether this call wrote it, previous the newest older brief kept in this language."""
    if lang not in LANGS:
        raise ValueError(f'lang must be one of {", ".join(LANGS)}')
    when = stamp(build)
    if not when:
        raise ValueError('there is no match data yet')
    folder = os.path.join(root, FOLDER)
    name = file_name(when, lang)
    path = os.path.join(folder, name)
    new = False
    try:
        with open(path, encoding='utf-8') as f:
            text = f.read()
    except FileNotFoundError:
        text = brief(build, lang)
        if keep:
            _put(path, text)
            new = True
    saved = os.path.isfile(path)
    return {'name': name, 'file': os.path.abspath(path), 'stamp': when, 'saved': saved, 'new': new,
            'previous': _previous(folder, name, lang), 'text': text, 'words': len(text.split()),
            'kb': max(1, round(len(text.encode('utf-8')) / 1024))}
