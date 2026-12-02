"""A coaching brief for other tools: one Markdown file that a coach, or an AI model, can read in one go.

Written from the built data, never from the logs, like Export: match data only (no log lines, tokens, account details
or names). In English or Traditional Chinese, from the texts the page shows. Three lengths, picked before it is made:

- short: the player in a few lines, the training plan with each item's numbers, why, drill and ball machine settings
  (items already working get their numbers only, as on the page), the findings, the last five sessions, the last
  session's notes, and what the terms mean. About 1,500 words for one player's AI matches.
- standard: all of short, and every plan item's why and drill with its last six sessions, the kinds of ball missed
  most, the notes on serves and returns, matches won against lost, form, ten sessions and three sessions' notes.
  About twice as long.
- detailed: all of standard, and ball machine settings for every item with a longer trend, the balls missed most over
  all matches too, the kinds of serve, how a session goes from its first match on, every AI level, thirty sessions
  and twelve sessions' notes. About four times as long.

Each brief is kept: latest(keep=True) writes export/coaching/coaching-<date>-<time>[-standard|-detailed][-zh].md,
named after the end of the newest match in the data, not the time it is written (short has no length in its name,
as briefs had before there were lengths). New matches make a new brief; with none since, the brief of that length
already there is the one, read back and not written again. The brief names that same time inside, so the same data
gives the same text.
"""
import json
import os
import re
from datetime import datetime, timedelta

from . import __version__

LANGS = ('en', 'zh')
LENGTHS = ('short', 'standard', 'detailed')
LENGTH = 'standard'     # the one picked unless the player picks another
FOLDER = os.path.join('export', 'coaching')  # in the workspace: one brief per data and length, never overwritten
PLAN_ON = 0.15      # builddata: an item is on the plan when closing its gap is worth this many points a match or more
SESSIONS = 5        # rows in each sessions table of the short brief
# What each length holds. Short is the brief as it was before there were lengths.
DEPTH = {
    'short': {'sessions': SESSIONS, 'notes': 1, 'working': 'numbers', 'trend': 0, 'misses': 0, 'misses_all': False,
              'serves': False, 'serve_kinds': 0, 'won_lost': False, 'form': False, 'shape': False, 'levels': False},
    'standard': {'sessions': 10, 'notes': 3, 'working': 'drill', 'trend': 6, 'misses': 5, 'misses_all': False,
                 'serves': True, 'serve_kinds': 0, 'won_lost': True, 'form': True, 'shape': False, 'levels': False},
    'detailed': {'sessions': 30, 'notes': 12, 'working': 'presets', 'trend': 20, 'misses': 8, 'misses_all': True,
                 'serves': True, 'serve_kinds': 12, 'won_lost': True, 'form': True, 'shape': True, 'levels': True},
}
NAME = re.compile(r'coaching-(\d{4}-\d\d-\d\d-\d{4})(?:-(standard|detailed))?(-zh)?\.md\Z')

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
    # the standard and detailed briefs
    'By session, share (tries)': '各節的比例（次數）',
    '## The balls you miss most': '## 最常失誤的球',
    '## The balls you miss most, online': '## 最常失誤的球（線上）',
    'The kinds of ball you miss more often than your usual rate for that kind of shot, the costliest first.':
        '比你這類擊球平常的失誤率更常失誤的球，代價最大的排在前面。',
    'Since {0}, {1} matches:': '自 {0} 起，共 {1} 場：',
    'All {0} matches:': '全部 {0} 場：',
    '{0}: missed {1} of {2} ({3}; usual {4}), {5} more misses a match than at your usual rate.':
        '{0}：{2} 次中失誤 {1} 次（{3}；平常 {4}），每場比平常多失誤 {5} 次。',
    '## Serves and returns': '## 發球與接發球',
    '## Serves and returns, online': '## 發球與接發球（線上）',
    '### Your serves': '### 你的發球',
    "### The AI's serves": '### AI 的發球',
    "### Your opponent's serves": '### 對手的發球',
    'Serve': '發球',
    'Serves': '發球數',
    'Their return landed': '對方接發球上桌',
    'Your third ball landed': '你的第三板上桌',
    '## Matches won and lost': '## 贏的比賽與輸的比賽',
    '## Matches won and lost, online': '## 贏的比賽與輸的比賽（線上）',
    'At {0}: the same measures in the matches you won and in the ones you lost.': '在{0}：同樣的數據，分成你贏的比賽和輸的比賽。',
    'Online: the same measures in the matches you won and in the ones you lost.': '線上：同樣的數據，分成你贏的比賽和輸的比賽。',
    'Measure': '數據',
    'Won': '贏',
    'Lost': '輸',
    'Matches': '場數',
    'Serves landed': '發球上桌',
    'Points that reach a third shot': '打到第三板的分',
    'Rally speed (m/s)': '相持球速度（m/s）',
    '## Form': '## 狀態',
    '## Form, online': '## 狀態（線上）',
    '### How a session goes': '### 一節之中的變化',
    'Matches in the session': '一節中的場次',
    'In the other matches': '其他場次',
    'Difference (likely range)': '差距（可能範圍）',
    '{0} ({1} to {2})': '{0}（{1} 至 {2}）',
    '## By AI level': '## 各 AI 等級',
    'From': '從',
    'To': '到',
    '## Notes from recent sessions': '## 最近幾節的筆記',
    'TERMS_MORE': (
        '- 每場多失誤：一場中比你這類擊球（接發球或相持球）平常的失誤率多失誤幾球。\n'
        '- 可能範圍：真正的差距大概落在的範圍；跨過 0 就沒有明顯差別。'),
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
TERMS_MORE_EN = (
    '- More misses a match: how many more balls of a kind you miss in a match than you would at your usual rate for that '
    'kind of shot (return or rally shot).\n'
    '- Likely range: where the true difference probably lies; a range that spans 0 is no clear difference.')
KIND ={'topspin': 'Topspin', 'little spin': 'Little spin', 'backspin': 'Backspin'}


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


def _signed(v):
    return '–' if v is None else f'{v:+.1f}'.replace('-', '−')


class _Brief:
    def __init__(self, build, lang, length=LENGTH):
        self.build, self.zh = build, lang == 'zh'
        self.d = DEPTH[length]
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

    def table(self, cols, rows):
        """A Markdown table: cols are labels to translate, rows lists of cells."""
        self.add('| ' + ' | '.join(self.t(c) for c in cols) + ' |', '|' + '---|' * len(cols))
        for cells in rows:
            self.add('| ' + ' | '.join(cells) + ' |')
        self.add('')

    def plan(self, rows, machine, main, online, trend=()):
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
            if not on_plan and self.d['working'] == 'numbers':     # as on the page: an item already working is its numbers only
                self.add('')
                continue
            if self.tx(r, 'why'):
                self.add(f"- {self.t('Why')}{self.colon}{self.tx(r, 'why')}")
            if self.tx(r, 'drill'):
                self.add(f"- {self.t('Drill')}{self.colon}{self.tx(r, 'drill')}")
            ms = sorted((m for m in machine if m['item'] == r['key'] and m.get('level') == r.get('level')), key=lambda m: m['order'])
            if ms and (on_plan or self.d['working'] == 'presets'):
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
            ts = sorted((x for x in trend if x['item'] == r['key'] and x.get('value') is not None),
                        key=lambda x: x['session'])[-self.d['trend']:] if self.d['trend'] else []
            if ts:
                self.add(f"- {self.t('By session, share (tries)')}{self.colon}"
                         + ('，' if self.zh else ', ').join(f"{x['date']} {_pct(x['value'])}"
                                                            + ('（{:,}）' if self.zh else ' ({:,})').format(x['tries']) for x in ts)
                         + ('。' if self.zh else '.'))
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
        rows = rows[-self.d['sessions']:]
        if not rows:
            return
        them = "On your opponent's serve" if online else "On the AI's serve"
        cols = ['Session', 'Date'] + ([] if online else ['Level']) + ['Matches won', 'Points won', 'On your serve', them,
                                                                      'Returns landed', 'Rally shots landed', 'Shots a point']
        self.add(self.t('## Recent sessions, online' if online else '## Recent sessions'), '')
        self.table(cols, ([str(s['n']), s['date']] + ([] if online else [str(s['level'])]) + [
            f"{s['wins']}/{s['matches']}", f"{_pct(s['pointRate'])} ({s['points']})", _pct(s.get('servePointRate')),
            _pct(s.get('returnPointRate')), _pct(s.get('returnsLanded')), _pct(s.get('rallyLanded')), _num(s.get('rallyLength'))]
            for s in rows))

    # ---- the standard and detailed briefs ----------------------------------------------------------------------
    @staticmethod
    def _at(rows, main):
        """The rows at the level the findings are about (999 online), or all of them when there is no such level."""
        lv = (main or {}).get('level')
        return [r for r in rows if r.get('level') == lv] if lv is not None else list(rows)

    def misses(self, rows, main, online):
        """The shot explorer's kinds of ball that cost most: since the plan's recent sessions, and in detailed over
        every match at that level too."""
        if not self.d['misses']:
            return
        rows = self._at(rows, main)
        scopes = ('recent', 'all') if self.d['misses_all'] else ('recent',)
        got = [(s, sorted((r for r in rows if r.get('scope') == s), key=lambda r: r['rank'])[:self.d['misses']]) for s in scopes]
        got = [(s, rs) for s, rs in got if rs]
        if len(got) == 2 and got[0][1][0]['matches'] == got[1][1][0]['matches']:   # the recent sessions are all of them
            got = got[:1]
        if not got:
            return
        self.add(self.t('## The balls you miss most, online' if online else '## The balls you miss most'), '',
                 self.t('The kinds of ball you miss more often than your usual rate for that kind of shot, the costliest first.'), '')
        for scope, rs in got:
            r0 = rs[0]
            self.add(self.t('Since {0}, {1} matches:', r0['from'], r0['matches']) if scope == 'recent' and r0.get('from')
                     else self.t('All {0} matches:', r0['matches']), '')
            for r in rs:
                self.add('- ' + self.t('{0}: missed {1} of {2} ({3}; usual {4}), {5} more misses a match than at your usual rate.',
                                       self.tx(r, 'label'), r['failed'], f"{r['n']:,}", _pct(r['rate']), _pct(r['usual']),
                                       _num(r['extra'], 2)))
            self.add('')

    def serves(self, notes, kinds, main, online):
        """The notes on serves and returns at the findings' level; in detailed also each kind of serve, both ways."""
        if not self.d['serves']:
            return
        notes = sorted(self._at(notes, main), key=lambda r: (r.get('who') != 'serve', r['rank']))
        kinds = self._at(kinds, main) if self.d['serve_kinds'] else []
        if not notes and not kinds:
            return
        self.add(self.t('## Serves and returns, online' if online else '## Serves and returns'), '')
        for r in notes:
            self.add('- ' + self.tx(r, 'text'))
        if notes:
            self.add('')
        for who, head in (('serve', '### Your serves'),
                          ('recv', "### Your opponent's serves" if online else "### The AI's serves")):
            rs = sorted((r for r in kinds if r.get('who') == who), key=lambda r: -r['n'])[:self.d['serve_kinds']]
            if not rs:
                continue
            self.add(self.t(head), '')
            if who == 'serve':
                self.table(['Serve', 'Serves', 'Points won', 'Their return landed', 'Your third ball landed'],
                           ([self.tx(r, 'label'), f"{r['n']:,} ({_pct(r['share'])})", _pct(r['pointRate']),
                             _pct(r.get('returnsLanded')), _pct(r.get('thirdLanded'))] for r in rs))
            else:
                self.table(['Serve', 'Serves', 'Points won', 'Returns landed'],
                           ([self.tx(r, 'label'), f"{r['n']:,} ({_pct(r['share'])})", _pct(r['pointRate']),
                             _pct(r.get('returnsLanded'))] for r in rs))

    def won_lost(self, rows, main, online):
        """The same measures in the matches won and in the ones lost, at the findings' level."""
        if not self.d['won_lost']:
            return
        rows = {r['result']: r for r in self._at(rows, main)}
        if not ('Won' in rows and 'Lost' in rows):
            return
        self.add(self.t('## Matches won and lost, online' if online else '## Matches won and lost'), '')
        if online:
            self.add(self.t('Online: the same measures in the matches you won and in the ones you lost.'), '')
        else:
            self.add(self.t('At {0}: the same measures in the matches you won and in the ones you lost.',
                            self.level(main, rows['Won']['level'])), '')
        them = "On your opponent's serve" if online else "On the AI's serve"
        measures = (('Matches', 'matches', str), ('Points won', 'pointRate', _pct), ('On your serve', 'servePointRate', _pct),
                    (them, 'returnPointRate', _pct), ('Serves landed', 'servesLanded', _pct),
                    ('Returns landed', 'returnsLanded', _pct), ('Rally shots landed', 'rallyLanded', _pct),
                    ('Points that reach a third shot', 'reach3Rate', _pct), ('Shots a point', 'rallyLength', _num),
                    ('Rally speed (m/s)', 'rallySpeed', _num))
        self.table(['Measure', 'Won', 'Lost'],
                   ([self.t(label)] + [('–' if rows[k].get(f) is None else fmt(rows[k][f])) for k in ('Won', 'Lost')]
                    for label, f, fmt in measures if rows['Won'].get(f) is not None or rows['Lost'].get(f) is not None))

    def form(self, notes, shape, online):
        """The written notes on form (and then the rating's, online); in detailed also how a session goes from its
        first match."""
        if not self.d['form']:
            return
        shape = sorted(shape, key=lambda r: r.get('order', 0)) if self.d['shape'] else []
        if not notes and not shape:
            return
        self.add(self.t('## Form, online' if online else '## Form'), '')
        for r in notes:
            self.add('- ' + self.tx(r, 'text'))
        if notes:
            self.add('')
        if shape:
            self.add(self.t('### How a session goes'), '')
            self.table(['Matches in the session', 'Matches', 'Matches won', 'Points won', 'In the other matches',
                        'Difference (likely range)'],
                       ([self.tx(r, 'label'), str(r['matches']), f"{r['wins']}/{r['matches']}", _pct(r.get('rate')),
                         _pct(r.get('rest')), self.t('{0} ({1} to {2})', _signed(r.get('diff')), _signed(r.get('lo')),
                                                     _signed(r.get('hi')))] for r in shape))

    def levels(self, rows):
        """Every AI level played: the session table's measures over all its matches."""
        if not self.d['levels'] or not rows:
            return
        self.add(self.t('## By AI level'), '')
        self.table(['Level', 'Matches', 'From', 'To', 'Points won', 'On your serve', "On the AI's serve", 'Returns landed',
                    'Rally shots landed', 'Shots a point'],
                   ([str(r['level']), str(r['matches']), r['from'], r['to'], f"{_pct(r['pointRate'])} ({r['points']:,})",
                     _pct(r.get('servePointRate')), _pct(r.get('returnPointRate')), _pct(r.get('returnsLanded')),
                     _pct(r.get('rallyLanded')), _num(r.get('rallyLength'))] for r in sorted(rows, key=lambda r: r['level'])))

    def _session_line(self, side, s):
        if side['online']:
            return self.t('Session {0}, {1}, {2} to {3}, online.', s['n'], s['date'], s['start'][:5], s['end'][:5])
        return self.t('Session {0}, {1}, {2} to {3}, against the AI at {4}.', s['n'], s['date'], s['start'][:5],
                      s['end'][:5], self.level(side['main'], s['level']))

    def last_session(self, ai, people):
        """The written notes of the last session (short), or of the last few (standard, detailed), on the side, AI or
        online, that was played last."""
        played = [x for x in (ai, people) if x['sessions']]
        if not played:
            return
        side = max(played, key=lambda x: x['sessions'][-1]['key'])
        if self.d['notes'] == 1:
            s = side['sessions'][-1]
            notes = [n for n in side['notes'] if n['session'] == s['key']]
            if not notes:
                return
            self.add(self.t('## Last session'), '', self._session_line(side, s), '')
            for n in sorted(notes, key=lambda n: n['rank']):
                self.add('- ' + self.tx(n, 'text'))
            self.add('')
            return
        shown = []
        for s in reversed(side['sessions']):
            notes = [n for n in side['notes'] if n['session'] == s['key']]
            if notes:
                shown.append((s, notes))
            if len(shown) == self.d['notes']:
                break
        if not shown:
            return
        self.add(self.t('## Notes from recent sessions'), '')
        for s, notes in shown:
            self.add(f'**{self._session_line(side, s)}**', '')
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


def file_name(when, lang='en', length=LENGTH):
    """coaching-2026-02-04-2150-standard.md (…-detailed.md, and …-zh.md in Chinese) for the data up to the match that
    ended at `when`. The short brief has no length in its name: coaching-2026-02-04-2150.md, as before lengths."""
    return ('coaching-' + when.replace(':', '').replace(' ', '-') + ('' if length == 'short' else '-' + length)
            + ('-zh' if lang == 'zh' else '') + '.md')


def _check(lang, length):
    if lang not in LANGS:
        raise ValueError(f'lang must be one of {", ".join(LANGS)}')
    if length not in LENGTHS:
        raise ValueError(f'length must be one of {", ".join(LENGTHS)}')


def _ranked(rows):
    return sorted(rows, key=lambda r: r['rank'])


def brief(build, lang='en', length=LENGTH):
    """The brief as one Markdown string, at one of LENGTHS. ValueError when there is no match data yet."""
    _check(lang, length)
    summary = {r['key']: r for r in _rows(build, 'summary')}
    summary_h = {r['key']: r for r in _rows(build, 'summary_h')}
    when = stamp(build)
    if (not summary and not summary_h) or not when:
        raise ValueError('there is no match data yet')
    b = _Brief(build, lang, length)
    findings, findings_h = _rows(build, 'findings'), _rows(build, 'findings_h')
    main = next((r for r in findings if r['key'] == 'main'), None)
    main_h = next((r for r in findings_h if r['key'] == 'main'), None)
    b.add(b.t('# Table tennis coaching brief'), '',
          b.t("From the player's own Eleven Table Tennis (VR) game logs, up to the match that ended {1}. Made by Eleven "
              "Dashboard {0}. Match data only: no names, accounts or log lines. The texts speak to the player as \"you\". "
              "\"The AI\" is the game's computer opponent. Percentages are of the tries given in brackets.",
              __version__, when), '')
    b.player(main, summary, summary_h)
    for h, fs, m, online in (('', findings, main, False), ('_h', findings_h, main_h, True)):
        b.plan(_rows(build, 'plan' + h), _rows(build, 'plan_machine' + h), m, online, _rows(build, 'plan_trend' + h))
        b.findings(fs, online)
        b.misses(_rows(build, 'shot_groups' + h), m, online)
        b.serves(_rows(build, 'serve_notes' + h), _rows(build, 'serve_types' + h), m, online)
        b.won_lost(_rows(build, 'won_vs_lost' + h), m, online)
        b.sessions(_rows(build, 'sessions' + h), online)
        b.form(_ranked(_rows(build, 'form_notes' + h)) + (_ranked(_rows(build, 'rating_notes_h')) if online else []),
               _rows(build, 'session_shape' + h), online)
        if not online:
            b.levels(_rows(build, 'levels'))
    b.last_session({'online': False, 'main': main, 'sessions': _rows(build, 'sessions'), 'notes': _rows(build, 'session_notes')},
                   {'online': True, 'main': main_h, 'sessions': _rows(build, 'sessions_h'), 'notes': _rows(build, 'session_notes_h')})
    more = (ZH['TERMS_MORE'] if b.zh else TERMS_MORE_EN).split('\n')
    more = [more[0]] * bool(b.d['misses']) + [more[1]] * b.d['shape']
    b.add(b.t('## Terms'), '', '\n'.join([ZH['TERMS'] if b.zh else TERMS_EN] + more), '')
    return '\n'.join(b.lines)


def size(text, lang):
    """How long a brief is: words in English, characters other than spaces in Chinese (which has no spaces)."""
    return len(''.join(text.split())) if lang == 'zh' else len(text.split())


def write(build, path, lang='en', length=LENGTH):
    """Write the brief to the file named (it is replaced if there). Returns {'file', 'words', 'chars', 'kb'}."""
    text = brief(build, lang, length)
    _put(path, text)
    return {'file': os.path.abspath(path), 'words': len(text.split()), 'chars': size(text, 'zh'),
            'kb': max(1, round(os.path.getsize(path) / 1024))}


def _put(path, text):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    part = path + '.part'
    with open(part, 'w', encoding='utf-8', newline='\n') as f:
        f.write(text)
    os.replace(part, path)


def _previous(folder, name, lang, length=LENGTH):
    """The newest older brief kept in this language and length, by name, or None."""
    me = NAME.match(name)
    try:
        names = os.listdir(folder)
    except OSError:
        return None
    kept = [(m.group(1), n) for n, m in ((n, NAME.match(n)) for n in names)
            if m and n != name and (m.group(2) or 'short') == length and bool(m.group(3)) == (lang == 'zh')
            and (not me or m.group(1) < me.group(1))]
    return max(kept)[1] if kept else None


def latest(root, build, lang='en', keep=False, length=LENGTH):
    """The brief for the data as it is now, at that length, in the workspace at root. If a brief for this data and
    length is kept already, that file is read back and nothing is written. If not, the brief is made; keep=True writes
    it as a new file. Returns {'name', 'file', 'stamp', 'length', 'saved', 'new', 'previous', 'text', 'words', 'chars',
    'kb'}: saved is whether the file is there now, new whether this call wrote it, previous the newest older brief kept
    in this language and length, chars the characters other than spaces (the size of a Chinese brief)."""
    _check(lang, length)
    when = stamp(build)
    if not when:
        raise ValueError('there is no match data yet')
    folder = os.path.join(root, FOLDER)
    name = file_name(when, lang, length)
    path = os.path.join(folder, name)
    new = False
    try:
        with open(path, encoding='utf-8') as f:
            text = f.read()
    except FileNotFoundError:
        text = brief(build, lang, length)
        if keep:
            _put(path, text)
            new = True
    saved = os.path.isfile(path)
    return {'name': name, 'file': os.path.abspath(path), 'stamp': when, 'length': length, 'saved': saved, 'new': new,
            'previous': _previous(folder, name, lang, length), 'text': text, 'words': len(text.split()),
            'chars': size(text, 'zh'), 'kb': max(1, round(len(text.encode('utf-8')) / 1024))}


def sizes(root, build):
    """How long each length is for the data as it is now: {length: {'en': words, 'zh': characters}}, from the kept
    brief where there is one, so the sizes match what Copy gives. Nothing is written."""
    return {n: {lang: size(latest(root, build, lang, False, n)['text'], lang) for lang in LANGS} for n in LENGTHS}
