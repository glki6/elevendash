"""elevendash: match analysis and a shareable dashboard from Eleven Table Tennis (Quest) game logs.

  elevendash init [DIR] [--quest HOST]   make a workspace: a private folder for your logs and results
  elevendash fetch [--quest HOST]        copy new logs from the Quest over Wi-Fi (Eleven's File Sharing)
  elevendash import PATH [PATH ...]      copy logs you got another way (USB cable, a file manager)
  elevendash build                       turn the logs into match data
  elevendash report                      print your last session: results, notes, win rates
  elevendash site [--out FILE]           write the dashboard as one HTML file you can open, send or host
  elevendash pdf [--out FILE]            print the dashboard to a PDF (needs Chrome, Edge or Chromium)
  elevendash app [--shortcut]            the dashboard in your browser, with a button that imports new logs
  elevendash update [--offline]          fetch, build, report and site in one go: the usual after-session step
  elevendash config [KEY=VALUE ...]      show or change settings: hand (auto, right, left), theme (dark, light),
                                         lang (en, zh: Traditional Chinese)
  elevendash backup [--out FILE]         one file with your logs, notes and settings, to move to another computer
  elevendash restore FILE [DIR]          unpack a backup into a new workspace and build it
  elevendash export [--format csv|json]  matches, points and shots as tables for other tools (match data only)
  elevendash coach [--length short|standard|detailed] [--out FILE|-]
                                         a coaching brief to paste into your own AI chat, kept in export/coaching
  elevendash plan [FILE|-] [--keep]      check your AI's answer to a brief (its plan) and keep it if it passes
  elevendash share --last N | --from DATE [--to DATE] | --match KEY
                                         a dashboard file of some matches only, to send to a coach
  elevendash machine [--put | --undo | --out FILE] [--item KEY ...]
                                         the training plan's ball machine presets: list them, put them on the Quest
                                         (a copy of its file is kept first), put that copy back, or write the file;
                                         --item picks the plan items (default: every item still to work on)
  elevendash demo [DIR]                  try it without a Quest: a workspace of made-up matches and its dashboard
  elevendash redact [--game | --full] LOG OUT
                                         a copy of a log without account, people or place: only what elevendash
                                         reads, every line about play (--game), or every line (--full)
  elevendash export-logs [--keep game|dashboard|full] [--log NAME ...] [--out DIR]
                                         a zip of your logs redacted that way (default: all of them, game lines),
                                         for analysis in other tools or someone's dashboard, in export/logs
  elevendash diagnose                    a report for a bug report: versions, counts and log problems, nothing private

Every command works on the workspace in the current folder, or the one named by --dir or ELEVENDASH_HOME.
Game logs contain your Eleven and Meta account tokens: keep the workspace private, share only the dashboard file.
"""
import argparse
import contextlib
import datetime
import io
import json
import os
import runpy
import sys
import tempfile

from . import __version__, fetch, logstore, progress, report, workspace
from .page import LANGS, THEMES, shown_lang
from .site import MADE_BY, build_site


def lower_priority():
    """Run as a background job, so the computer stays responsive while a long build runs."""
    if os.name == 'nt':
        try:
            import ctypes
            k = ctypes.windll.kernel32
            k.SetPriorityClass(k.GetCurrentProcess(), 0x40)      # IDLE_PRIORITY_CLASS
        except Exception:
            pass
    else:
        try:
            os.nice(19)
        except (AttributeError, OSError):
            pass


def log_count(ws):
    return len(logstore.names(ws.logs))


def do_fetch(ws, quest=None, say=print, pack=True):
    """Copy new logs from the Quest. pack=False leaves them plain, to be read first and compressed after (do_pack)."""
    host = quest or ws.config().get('quest')
    if not host:
        say('No Quest address yet. Start File Sharing in Eleven (Settings > Network Settings > File Sharing) and run '
            '"elevendash fetch --quest <the address it shows>". Or copy logs in with "elevendash import".')
        return None
    host = fetch.normalize_host(host)
    if quest:
        ws.set(quest=host)
    say(f'Checking the Quest at {host} ...')
    got = fetch.from_quest(host, ws.logs, say, pack=pack)
    say(f'  {len(got)} log file(s) copied.' if got else '  No new logs on the Quest.')
    return got


def do_pack(ws, say=print):
    """Compress the logs left plain by an import that read them first (and any kept as .gz by 1.2)."""
    if logstore.to_pack(ws.logs):
        say('Compressing the logs ...')
        logstore.compress_all(ws.logs, say)


def do_build(ws, verbose=False, say=print, only=None, out=None, picks_only=False, step=progress.nobody):
    """Build the workspace's data. With only (match keys) and out (a folder), build those matches alone into that
    folder, with no video links, and leave the workspace's own data as it is (do_share). picks_only: nothing but the
    patches the levels count has changed (patches.py), so what is online and the practice stay as they are. step: told how far
    the build is (progress.py)."""
    n = log_count(ws)
    if not n:
        raise SystemExit(f'No game logs in {ws.logs} yet. Run "elevendash fetch" or "elevendash import" first.')
    say(f'Building match data from {n} log file(s) ...')
    from . import health, i18n
    build = out or ws.build
    # links to session recordings (videos.json, youtube/): off unless the hidden setting videos=on is set
    with_videos = only is None and ws.config().get('videos') == 'on'
    videos = ws.videos if with_videos else os.path.join(build, 'no-videos.json')       # a file that is not there

    def run(side, **given):
        """One pass of the builder: 'ai' writes every match and the sums against the AI, 'people' the online sums."""
        argv = sys.argv
        sys.argv = ['elevendash.builddata', ws.logs, build, videos, ws.config().get('hand', 'auto'), side]
        try:
            sink = contextlib.nullcontext() if verbose else contextlib.redirect_stdout(io.StringIO())
            with sink:
                return runpy.run_module('elevendash.builddata', init_globals=given, run_name='__main__', alter_sys=False)
        finally:
            sys.argv = argv
            i18n.set_voice(None)

    def drop_online():
        for name in os.listdir(build):
            if name.endswith('_h.json'):
                os.remove(os.path.join(build, name))

    # what each log reads as is kept in build/parsed.sqlite, so only new or grown logs are read (parsed.py)
    made = run('ai', STEP=step, CACHE=ws.parsed, PICKS=ws.config().get('patches'), **({} if only is None else {'ONLY': set(only)}))
    fresh, kept = made.get('READ') or (0, 0)
    if kept:
        say(f'  {fresh} log file(s) read, {kept} unchanged since the last build.')
    if picks_only and not fresh:
        pass
    elif any(not m['ai'] for m, *_ in made['M']):
        try:        # the online side is built from the same matches; if it fails, the rest of the dashboard stands
            run('people', PARSED=(made['M'], made['PROBLEMS'], made['STOPPED']))
        except Exception as e:
            drop_online()
            say(f'  The online side could not be built ({type(e).__name__}: {e}). Everything else is unaffected; '
                'please report this at https://github.com/glki6/elevendash/issues.')
    else:
        drop_online()
    if only is not None:
        return {}
    from . import plans, practice
    step('plans')
    try:        # ball machine practice, the evidence that a plan's drills were done (only new or grown logs are read)
        if fresh or not picks_only:
            practice.update(ws.logs, build)
    except Exception as e:
        say(f'  Ball machine practice could not be read ({type(e).__name__}: {e}). Everything else is unaffected.')
    try:        # the plan from the player's own AI that steers the Training plan, with how it went since
        plans.to_build(ws.root, build)
    except Exception as e:
        say(f'  Your AI plan could not be added to the dashboard ({type(e).__name__}: {e}). Everything else is unaffected.')
    if not picks_only:
        with open(os.path.join(build, MADE_BY), 'w', encoding='utf-8', newline='\n') as f:
            f.write(__version__ + '\n')
    say(f'  Data in {ws.build}')
    stopped = made.get('STOPPED') or []
    if stopped:
        say(f'  {len(stopped)} match{"es" if len(stopped) != 1 else ""} stopped before the end (a restart or a quit) '
            'left out: only matches played to the end count.')
    for line in health.advice(made.get('PROBLEMS')):
        say(line)
    return made.get('PROBLEMS') or {}       # {log name: what looks misread in it}; the app lists these after an import


def match_rows(ws):
    """The workspace's matches as built: [{key, date, session, ...}], oldest first."""
    try:
        with open(os.path.join(ws.build, 'matches.json'), encoding='utf-8') as f:
            return json.load(f)['rows']
    except (OSError, ValueError, KeyError):
        raise SystemExit('No match data yet. Run "elevendash build" first.')


def do_share(ws, keys, out=None, say=print, theme=None, lang=None):
    """A dashboard file built from some matches only, to send to a coach instead of the whole history. It is built
    as if those were all the matches there are: nothing of the others is in the file, and no video links.
    Returns (the file, how many matches)."""
    want = set(keys)
    keys = [r['key'] for r in match_rows(ws) if r['key'] in want]
    if not keys:
        raise SystemExit('None of those matches are in your data. Pick matches from the dashboard, or see "elevendash share --help".')
    n = len(keys)
    stamp = datetime.datetime.now().strftime('%Y-%m-%d-%H%M')
    out = os.path.abspath(out or os.path.join(ws.root, 'share', f'elevendash-{n}-match{"" if n == 1 else "es"}-{stamp}.html'))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    c = ws.config()
    with tempfile.TemporaryDirectory(dir=ws.root, prefix='.share-') as tmp:         # beside the data, never in the system's temp folder
        try:
            do_build(ws, say=lambda *a: None, only=keys, out=tmp)
            build_site(tmp, out, videos=False, theme=theme or c.get('theme', 'dark'), lang=lang or c.get('lang', 'en'))
        except SystemExit:
            raise
        except Exception as e:
            raise SystemExit(f'A dashboard of only {"that match" if n == 1 else f"those {n} matches"} could not be built '
                             f'({type(e).__name__}: {e}). Try a few more matches, and please report this at '
                             'https://github.com/glki6/elevendash/issues.')
    say(f'Shared dashboard: {out} ({n} match{"" if n == 1 else "es"}, {os.path.getsize(out) // 1024:,} KB).')
    say('  It holds those matches only, as match data: no logs, tokens, account details or names.')
    return out, n


def share_keys(ws, last=None, since=None, until=None, matches=()):
    """The matches an "elevendash share" command names: the last N sessions, a stretch of dates, and single matches."""
    rows = match_rows(ws)
    keys = set(matches)
    if last:
        sessions = sorted({r['session'] for r in rows})[-last:]
        keys |= {r['key'] for r in rows if r['session'] in sessions}
    if since or until:
        keys |= {r['key'] for r in rows if (since or '') <= r['date'] <= (until or '9999')}
    return [r['key'] for r in rows if r['key'] in keys]


def need_data(ws):
    if not os.path.exists(os.path.join(ws.build, 'sessions.json')):
        raise SystemExit('No match data yet. Run "elevendash build" first.')


def do_machine(ws, put=False, undo=False, out=None, items=None, say=print):
    """The training plan's ball machine presets: list them; --put puts them on the Quest; --undo puts the newest copy
    kept back; --out writes the Quest's file with them added to a file here (reads only). items: the plan item keys to
    put (--item); none given is the items of your AI's plan in use (build/ai_plan.json), else every item still to work
    on, as the page picks them for the ball machine."""
    from . import app, machine, plans
    need_data(ws)
    a = app.App(ws, open_browser=False)
    if undo:
        v = a.machine_undo()
        say(f'Put back on the Quest: {v["put_back"]} (kept in {os.path.join(ws.root, app.MACHINE_BACKUPS)}).')
        say('Quit Eleven and start it again: it reads the ball machine file when it starts.')
        return 0
    plan, rows = a._plan_rows()
    every = machine.choices(plan, rows)
    if not every:
        say('No item of the training plan has ball machine settings yet.')
        return 1
    try:
        with open(os.path.join(ws.build, plans.PAGE + '.json'), encoding='utf-8') as f:
            ai = sorted(json.load(f)['rows'], key=lambda r: r['n'])
    except (OSError, ValueError, KeyError, TypeError):
        ai = []
    known = {r['key'] for r, _, _ in every}
    ai_keys = [r['key'] for r in ai if r.get('key') in known]
    if items is None and ai_keys:
        items = ai_keys
    if not put and not out:
        for r, ms, need in every:
            on = r['key'] in ai_keys if ai_keys else need
            combo = r['key'].startswith(machine.COMBO)
            say(f'{"[x]" if on else "[ ]"} {r["key"]:<10} {r.get("title", r["key"])}: {ms[0]["balls"]} balls '
                f'({" then ".join(m["kind"] for m in ms)}){", a combo" if combo else "" if need else ", already working"}'
                f'{", in your AI plan " + ai[0]["plan"] if r["key"] in ai_keys else ""}')
        say(f'[x]: {"in your AI plan " + ai[0]["plan"] if ai_keys else "still to work on"}, put by default. elevendash '
            'machine --put puts them on the Quest (--item KEY for others); --out FILE writes the file here instead.')
        return 0
    machine.plan_items(plan, rows, items)
    if out:
        host = a._machine_host()
        before = fetch.machine_get(host)
        if before is None:
            raise ValueError('There is no ball machine file on the Quest yet. In Eleven, open the ball machine, save any '
                             'preset once, then try again.')
        text, info = machine.merge(before, plan, rows, items)
        with open(out, 'w', encoding='utf-8', newline='') as f:
            f.write(text)
        say(f'Written: {out} ({len(info["added"])} presets added). Upload it on File Sharing\'s page, in the settings folder.')
        return 0
    info = a.machine_put(items)
    nums = [p['number'] for p in info['added']]
    span = f'numbers {nums[0]} to {nums[-1]}' if len(nums) > 1 else f'number {nums[0]}'
    own = f', after your own presets (up to {info["top"]})' if info['top'] else ''
    each = ('' if not any(p['drill'] for p in info['added']) else ', each also a drill of its own with the same name'
            if len({p['item'] for p in info['added']}) == len(info['added']) else
            ", each item also a drill of its own (a combo's two presets in one, in order)")
    say(f"In the game's ball machine as {span}{own}{each}:")
    for p in info['added']:
        say(f'  {p["name"]}{"  (on)" if p["on"] else ""}')
    n = lambda k, one, many: f'{k} {one if k == 1 else many}'
    say(f'On the Quest: {n(len(info["added"]), "preset", "presets")} added, '
        f'{n(info["removed"], "earlier one", "earlier ones")} from the dashboard replaced, '
        f'your own {info["kept"]} kept and switched off. A copy of the file before: {info["backup"]}')
    say('Quit Eleven and start it again: it reads the ball machine file when it starts.')
    return 0


def do_report(ws, say=print):
    need_data(ws)
    for line in report.session_report(ws.build):
        say(line)


def do_site(ws, out=None, videos=True, say=print, theme=None, lang=None, step=progress.nobody):
    need_data(ws)
    out = out or os.path.join(ws.site, 'index.html')
    c = ws.config()
    build_site(ws.build, out, videos=videos, theme=theme or c.get('theme', 'dark'), lang=lang or c.get('lang', 'en'), step=step)
    say(f'Dashboard: {out} ({os.path.getsize(out) // 1024:,} KB). Open it in a browser; it works offline.')
    return out


SETTINGS = {
    'hand': (('auto', 'right', 'left'), 'the hand you hold the paddle in; auto reads it from the game logs'),
    'theme': (THEMES, 'how the dashboard and PDF open; the page has a switch for the other'),
    'lang': (LANGS, 'the language the dashboard and PDF open in: en, or zh for Traditional Chinese'),
}
# kept in the code but off and not listed: links to session recordings (videos.json, made by youtube/). Shown by
# "elevendash config" only once set; videos=on takes effect at the next build.
HIDDEN = {'videos': (('off', 'on'), 'links to the session recordings in videos.json')}


def do_config(ws, pairs, say=print):
    """Show the settings, or set KEY=VALUE pairs. A changed hand takes effect at the next build."""
    new = {}
    every = dict(SETTINGS, **HIDDEN)
    for pair in pairs:
        key, _, value = pair.partition('=')
        if key not in every or value not in every[key][0]:
            choices = '; '.join(f'{k}={"|".join(v[0])}' for k, v in SETTINGS.items())
            say(f'elevendash config: {pair!r} is not a setting. Settings: {choices}')
            return 2
        new[key] = value
    if new:
        ws.set(**new)
    c = ws.config()
    for key, (choices, text) in every.items():
        if key in SETTINGS or c.get(key, choices[0]) != choices[0]:
            say(f'{key} = {c.get(key, choices[0])}    ({text})')
    if 'hand' in new or 'videos' in new:
        say('Run "elevendash build" for it to reach the data.')
    return 0


def do_demo(path, say=print):
    """A workspace of generated logs (src/elevendash/sample.py), built and drawn: the whole tool without a Quest."""
    from . import sample
    ws = workspace.init(path)
    if log_count(ws):
        say(f'{ws.logs} already holds game logs. Pick a new or empty folder for the demo, so made-up matches never mix '
            'with real ones.')
        return 2
    ws.set(sample=True)
    names = sample.write_logs(ws.logs)
    say(f'Demo workspace: {ws.root} ({len(names)} made-up sessions: {len(sample.SESSIONS)} against the AI, {len(sample.ONLINE)} online)')
    do_build(ws, say=say)
    say('')
    do_report(ws, say=say)
    say('')
    do_site(ws, say=say)
    return 0


def do_redact(src, dst, say=print, full=False, keep=None):
    from .redact import redact_file
    keep = keep or ('full' if full else 'dashboard')
    try:
        n = redact_file(src, dst, keep=keep)
    except (OSError, ValueError) as e:
        say(f'elevendash redact: {e}')
        return 1
    say(f'Redacted copy: {dst}')
    if keep == 'full':
        say(f"  Every line kept: {n['fields']} fields cleared, {n['mentions']} more mentions of their values and tokens, "
            f"{n['addresses']} network addresses, {n['dropped']} lines of UserCommunication dropped. Read it before you "
            "share it: a game update can add fields this does not know.")
    elif keep == 'game':
        say(f"  Every line about play: {n['kept']:,} lines kept (what elevendash reads, and the game logic, ball "
            f"physics, the AI, tracking, the serve and the score), {n['dropped']:,} left out (account, network, voice, "
            f"other players); {n['fields'] + n['mentions']} private values cleared in the lines kept.")
    else:
        say(f"  Only what elevendash reads: {n['kept']:,} lines kept (ball contacts, scores, match starts and ends, the AI "
            f"level, your paddle hand, ratings with stand-in player ids), {n['dropped']:,} left out.")
    if n['left']:
        say(f"  {n['left']} cleared value(s) still appear in the text: do not share this copy; please report it.")
        return 1
    return 0


def do_export_logs(ws, keep='game', names=None, out=None, say=print, lang=None):
    from .redact import export_logs
    lang = shown_lang(lang or ws.config().get('lang'))
    say(f'Exporting {"all your" if names is None else len(names)} logs ({keep}) ...')
    path, n = export_logs(ws.logs, out or os.path.join(ws.root, 'export', 'logs'), keep, names, say=say, lang=lang)
    say(f"Logs exported: {path} ({n['logs']} logs, {n['lines']:,} lines, {n['bytes'] / 1048576:.1f} MB). Account, "
        "people and place details are taken out; README.txt in it says what it keeps.")
    return path, n


def do_plan_history(ws, say=print):
    """elevendash plan --history: every plan kept, newest first: what it asked, the practice of it the logs show, and
    how its targets went in its own time (the follow-up the app shows under Ask your own AI)."""
    from . import facts, plans, practice
    recs = plans.load(ws.root)
    if not recs:
        say('No plan kept yet: elevendash coach writes a brief for your AI, and elevendash plan checks and keeps its answer.')
        return 0
    rows = [r for r in facts.shots(ws.build) if r.get('vs') == 'AI']
    for h in plans.track(recs, rows, practice.rows(ws.build)):
        names = ', '.join(f"{plans.item_id(f.get('plan_item'))} {plans._s(f.get('title'), 120)}".strip()
                          for f in plans.focus(h.get('plan')))
        state = 'in use' if h['newest'] else 'still used' if h['used'] else f"stopped {str(h.get('withdrawn'))[:16].replace('T', ' ')}"
        say(f"{h.get('id')}, kept {str(h.get('saved_at') or '')[:16].replace('T', ' ')}, {state}" + (f': {names}.' if names else '.'))
        when = (f"since it (matches after {h.get('created')})" if h['newest'] else
                f"in its time (matches after {h.get('created')}" + (f" up to {h['upto']}" if h['upto'] else '') + ')')
        span = '' if not h['first'] else f", {h['first']}" + (f" to {h['last']}" if h['last'] != h['first'] else '')
        other = f", and {h['other_matches']} at other levels or against the game's other AI, not counted" if h['other_matches'] else ''
        say(f"  {when[0].upper() + when[1:]}: {h['matches']} match(es) at level {h['level']}{span}{other}.")
        for w in h['work']:
            say(f"  {w['item']} asked: {w['asked_text']}")
            say(f"  {w['item']} done: {w['done_text']}")
        for t in h['targets']:
            if t.get('status') == 'unknown metric':
                say(f"  {t.get('metric')}: not a measure the dashboard knows.")
                continue
            if t.get('status') == 'measure changed':
                say(f"  {t.get('label') or t.get('metric')}: measured another way since this plan was kept, so not compared.")
                continue
            then = f"{t['then_pct']}% of {t['then_tries']:,} tries" if t.get('then_pct') is not None else 'no figure'
            since = f"{t['after_pct']}% of {t['after_tries']:,} tries" if t['after_tries'] else 'no tries'
            say(f"  {t['label']}: before {then}, {'since' if h['newest'] else 'in its time'} {since}, target "
                f"{t.get('target_pct')}% (judged after {t['min_tries']:,} tries): {t['status']}.")
            if t.get('reading'):
                say(f"    {t['reading']}")
    return 0


def do_ask(ws, a, say=print):
    """elevendash ask: the brief kept and sent to the player's own AI (model.py), its answer checked and kept when it
    passes; when it does not, the fix message goes back to it once. The AI connected in the app, or --url/--model."""
    from . import coach, model, plans
    need_data(ws)
    c = dict(ws.config())
    if a.url:
        c.update(ai_url=a.url, ai_key='')
    if a.model:
        c['ai_model'] = a.model
    if os.environ.get('ELEVENDASH_AI_KEY'):
        c['ai_key'] = os.environ['ELEVENDASH_AI_KEY']
    if not c.get('ai_url'):
        say('No AI is connected: connect it in the app (Ask your own AI › Connect your AI), or give --url.')
        return 2
    try:
        model.endpoint(c['ai_url'])
    except ValueError as e:
        say(f'elevendash ask: {e}')
        return 2
    got = coach.latest(ws.root, ws.build, keep=True, length=a.length)
    b = coach.kept(ws.root, got['name'])
    where = model.host_of(c['ai_url']) + ('' if model.is_local(c['ai_url']) else ', which may be online')
    say(f'Brief, {a.length}, kept as {got["name"]} ({got["words"]:,} words): sending it to your AI at {where}.')
    stages = {'fixing': 'It did not pass the checks: sending it the fix message.', 'asking': 'Waiting for its answer...'}
    try:
        answer, rounds, res = model.conversation(c, got['text'], lambda t: plans.check(t, b), 1,
                                                 lambda st: stages.get(st) and say(stages[st]))
    except model.ModelError as e:
        say(str(e))
        return 1
    say('Its plan passes the checks' + (' after one fix.' if rounds > 1 else '.') if res['ok'] else
        f'Its plan has {len(res["errors"])} problem(s)' + (' even after the fix message.' if rounds > 1 else '.'))
    for w in res['warnings']:
        say('  warning: ' + w)
    if res['ok']:
        rec = plans.keep(ws.root, res['plan'], b, res)
        say(f'Kept as {rec["id"]} in {plans.FILE}.')
        try:
            plans.to_build(ws.root, ws.build)
            say('The Training plan shows it once the dashboard is drawn again (elevendash site).')
        except Exception as e:      # the plan is kept; the next build tries the page again
            say(f'It could not be added to the dashboard now ({type(e).__name__}); the next build tries again.')
        return 0
    for e in res['errors']:
        say('  ' + e)
    path = os.path.join(ws.root, coach.FOLDER, got['name'] + '-answer.md')
    with open(path, 'w', encoding='utf-8', newline='\n') as f:
        f.write(answer)
    say(f'Its answer is in {path}: correct it and run elevendash plan on it (--keep keeps it as it is), or ask again.')
    return 1


def do_books(ws, a):
    """elevendash books [list | add FILE | remove ID | edit ID | mode passages|own | search QUERY]."""
    from . import books
    cmd = a.books_cmd or 'list'
    if cmd == 'add':
        info = books.add(ws.root, a.file, title=a.title, author=a.author, lang=a.lang, say=print)
        print(f"Added as {info['id']}. Briefs now take passages from it for the measures worth practising; the book "
              'stays on this computer (never in backups, exports or the repository).')
        return 0
    if cmd == 'remove':
        books.remove(ws.root, a.id)
        print(f'Removed {a.id}.')
        return 0
    if cmd == 'edit':
        info = books.edit(ws.root, a.id, title=a.title, author=a.author, lang=a.lang)
        print(f"{info['id']}: {info.get('title')}" + (f", {info['author']}" if info.get('author') else '') + f" ({info.get('language')})")
        return 0
    if cmd == 'mode':
        ws.set(**{books.SETTING: a.mode})
        print('Briefs now carry passages from your books.' if a.mode == 'passages' else
              'Briefs now carry no passages: they ask your AI to name the book and page it uses from the books it has.')
        return 0
    if cmd == 'search':
        got = books.search(ws.root, a.query, max(1, min(a.n, 20)))
        if not got:
            print('No passage answers that.' if books.listing(ws.root) else 'No books yet: elevendash books add FILE.')
        for p in got:
            ws_ = p['text'].split()
            print(f"- {books.ref(p)}\n  {' '.join(ws_[:40])}{' …' if len(ws_) > 40 else ''}")
        return 0
    have = books.listing(ws.root)
    m = books.mode(ws.root)
    print(f"Mode: {m} ({'passages from these books go in the brief' if m == 'passages' else 'your AI has your books; no passages'})"
          + ('' if books.pdf_ok() else '. PDF books need pypdf (pip install pypdf).'))
    if not have:
        print('No books yet: elevendash books add FILE (EPUB, PDF, Markdown or text).')
    for b in have:
        print(f"  {b['id']}  {b.get('title')}" + (f", {b['author']}" if b.get('author') else '')
              + f"  ({b.get('format')}, {b.get('language')}, {b.get('passages'):,} passages, {b.get('words'):,} words)")
    return 0


def main(argv=None):
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except (AttributeError, ValueError):
        pass
    ap = argparse.ArgumentParser(prog='elevendash', description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('--version', action='version', version=f'elevendash {__version__}')
    ap.add_argument('--dir', help='the workspace folder (default: ELEVENDASH_HOME, else the current folder)')
    ap.add_argument('--nice', action='store_true', help='run at the lowest CPU priority')
    sub = ap.add_subparsers(dest='cmd', required=True)
    p = sub.add_parser('init', help='make a workspace')
    p.add_argument('path', nargs='?', default='.', help='the folder to use (default: the current folder)')
    p.add_argument('--quest', help="the Quest's File Sharing address, host or host:port")
    p = sub.add_parser('fetch', help='copy new logs from the Quest over Wi-Fi')
    p.add_argument('--quest', help="the Quest's File Sharing address (remembered for next time)")
    p = sub.add_parser('import', help='copy logs from files or folders')
    p.add_argument('paths', nargs='+')
    p = sub.add_parser('build', help='turn the logs into match data')
    p.add_argument('-v', '--verbose', action='store_true', help='list every data file written')
    sub.add_parser('report', help="print your last session's report")
    for name, text in (('site', 'write the dashboard as one HTML file'), ('pdf', 'print the dashboard to a PDF')):
        p = sub.add_parser(name, help=text)
        p.add_argument('--out', help='where to write it')
        # a PDF is made to be sent: it never carries the links to your (unlisted) uploads; the flag stays for old scripts
        p.add_argument('--no-videos', action='store_true', help=argparse.SUPPRESS)     # for old scripts; video links are off
        p.add_argument('--theme', choices=THEMES, help='dark or light (default: the theme setting, else dark)')
        p.add_argument('--lang', choices=LANGS, help='en, or zh for Traditional Chinese (default: the lang setting, else en)')
    p = sub.add_parser('config', help='show or change settings')
    p.add_argument('pairs', nargs='*', metavar='KEY=VALUE', help='hand=auto|right|left, theme=dark|light, lang=en|zh')
    p = sub.add_parser('backup', help='write one file holding your logs, notes and settings')
    p.add_argument('--out', help='where to write it (default: backups/ in the workspace)')
    p = sub.add_parser('restore', help='unpack a backup into a new workspace and build it')
    p.add_argument('file', help='the backup (elevendash-backup-*.zip)')
    p.add_argument('path', nargs='?', help='the folder to restore into (default: --dir, ELEVENDASH_HOME, else the current folder)')
    p = sub.add_parser('export', help='write matches, points and shots as CSV or JSON')
    p.add_argument('--format', choices=('csv', 'json'), default='csv')
    p.add_argument('--out', help='the folder to write into (default: export/ in the workspace)')
    p = sub.add_parser('plan', help="check your AI's answer to a brief and keep the plan if it passes")
    p.add_argument('file', nargs='?', help='the answer as a file (default, or -: read it from the input)')
    p.add_argument('--keep', action='store_true', help='keep the plan even if it does not pass the checks')
    p.add_argument('--history', action='store_true',
                   help='instead: every plan kept and how its targets went, each in its own time')
    p = sub.add_parser('coach', help='write a coaching brief to paste into your own AI chat')
    p.add_argument('--length', choices=('short', 'standard', 'detailed'), default='standard',
                   help='short (for a small model), standard (the default) or detailed (for a large model)')
    p.add_argument('--out', help='the file to write (default: export/coaching, named after your newest match and the '
                                 'length, kept so that elevendash plan can check the answer; - prints it)')
    p = sub.add_parser('ask', help='send a coaching brief to your own AI, connected in the app, and check and keep its plan')
    p.add_argument('--length', choices=('short', 'standard', 'detailed'), default='standard',
                   help='short (for a small model), standard (the default) or detailed (for a large model)')
    p.add_argument('--url', help="your AI's address for this time only (default: the one connected in the app), e.g. "
                                 'http://127.0.0.1:11434/v1; a key, if it needs one, in ELEVENDASH_AI_KEY')
    p.add_argument('--model', help="the model's name, for this time only")
    p = sub.add_parser('books', help='your own coaching books, for passages in the coaching brief (they stay on this computer)')
    bs = p.add_subparsers(dest='books_cmd')
    bs.add_parser('list', help='the books added (the default)')
    q = bs.add_parser('add', help='add a book: EPUB, PDF (needs pypdf), Markdown or text')
    q.add_argument('file')
    q.add_argument('--title')
    q.add_argument('--author')
    q.add_argument('--lang', help='its language, as a code such as en or es (default: from the book)')
    q = bs.add_parser('remove', help='take a book out (by its id, as the list shows)')
    q.add_argument('id')
    q = bs.add_parser('edit', help="change a book's title, author or language")
    q.add_argument('id')
    q.add_argument('--title')
    q.add_argument('--author')
    q.add_argument('--lang')
    q = bs.add_parser('mode', help='passages: the brief carries passages from your books (the default); own: your AI '
                                   'already has your books, and the brief asks it to name book and page')
    q.add_argument('mode', choices=('passages', 'own'))
    q = bs.add_parser('search', help='what your books say on a question (the passages a brief would choose from)')
    q.add_argument('query')
    q.add_argument('-n', type=int, default=5, help='how many passages (default 5)')
    p = sub.add_parser('share', help='write a dashboard of some matches only, to send to a coach')
    p.add_argument('--last', type=int, metavar='N', help='the last N sessions')
    p.add_argument('--from', dest='since', metavar='DATE', help='matches from this day on (YYYY-MM-DD)')
    p.add_argument('--to', dest='until', metavar='DATE', help='matches up to this day (YYYY-MM-DD)')
    p.add_argument('--match', action='append', default=[], metavar='KEY', help='one match, by its start: "YYYY-MM-DD HH:MM:SS" (may repeat)')
    p.add_argument('--out', help='where to write it (default: share/ in the workspace)')
    p.add_argument('--theme', choices=THEMES)
    p.add_argument('--lang', choices=LANGS)
    p = sub.add_parser('machine', help="the training plan's presets for Eleven's ball machine")
    g = p.add_mutually_exclusive_group()
    g.add_argument('--put', action='store_true', help="put them in the Quest's ball machine file (a copy of it is kept in backups/ball-machine)")
    g.add_argument('--undo', action='store_true', help='put the newest copy kept back on the Quest')
    g.add_argument('--out', help="write the Quest's ball machine file with them added here instead (reads the Quest, writes nothing there)")
    p.add_argument('--item', action='append', metavar='KEY',
                   help='a plan item to train (its key, as the list shows); again for more. Default: every item still to work on')
    p = sub.add_parser('update', help='fetch, build, report and site in one go')
    p.add_argument('--offline', action='store_true', help='do not contact the Quest; rebuild from the logs you have')
    p.add_argument('--quest', help="the Quest's File Sharing address (remembered for next time)")
    p.add_argument('--no-videos', action='store_true', help=argparse.SUPPRESS)
    p = sub.add_parser('app', help='open the dashboard in your browser, with an Import button (runs until you close it)')
    p.add_argument('--port', type=int, default=None, help='the local port (default 8737, or any free one)')
    p.add_argument('--no-browser', action='store_true', help='start the app without opening a browser tab')
    p.add_argument('--shortcut', action='store_true', help='add Eleven Dashboard to the Start menu and the desktop (Windows), then stop')
    p = sub.add_parser('demo', help='make a workspace of made-up matches and build its dashboard (no Quest needed)')
    p.add_argument('path', nargs='?', default='elevendash-demo', help='a new or empty folder (default: elevendash-demo)')
    p = sub.add_parser('redact', help='write a copy of a log without account, people or location data')
    p.add_argument('log', help='the game log (ALL-*.log)')
    p.add_argument('out', help='where to write the redacted copy (a new file)')
    g = p.add_mutually_exclusive_group()
    g.add_argument('--game', action='store_true', help='keep every line about play too (for analysis in other tools)')
    g.add_argument('--full', action='store_true', help='keep every line, not only the ones elevendash reads (read it before you share it)')
    p = sub.add_parser('export-logs', help='write a zip of your logs without account, people or location data')
    p.add_argument('--keep', choices=('game', 'dashboard', 'full'), default='game',
                   help="game: every line about play (default); dashboard: only what elevendash reads, for someone's "
                        "dashboard; full: every line (read it before you share it)")
    p.add_argument('--log', action='append', metavar='NAME', help='one log, by its name (ALL-….log); again for more. Default: all')
    p.add_argument('--out', help='the folder to write the zip into (default: export/logs in the workspace)')
    p = sub.add_parser('diagnose', help='write a report to paste into a bug report (versions, counts, log problems; nothing private)')
    p.add_argument('--quick', action='store_true', help='do not read the logs again (counts and sizes only)')
    a = ap.parse_args(argv)
    if a.nice:
        lower_priority()

    if a.cmd == 'init':
        ws = workspace.init(a.path, fetch.normalize_host(a.quest) if a.quest else None)
        print(f'Workspace ready: {ws.root}')
        print('Next: "elevendash fetch --quest <address>" (Eleven > Settings > Network Settings > File Sharing), '
              'or "elevendash import <folder with ALL-*.log files>".')
        return 0
    if a.cmd == 'demo':
        return do_demo(a.path)
    if a.cmd == 'app':
        from . import app
        try:
            return app.run(a.dir, a.port or app.PORT, open_browser=not a.no_browser, shortcut=a.shortcut)
        except (OSError, RuntimeError, ValueError) as e:
            print(f'elevendash app: {e}', file=sys.stderr)
            return 1
    if a.cmd == 'redact':
        return do_redact(a.log, a.out, keep='full' if a.full else 'game' if a.game else 'dashboard')
    if a.cmd == 'restore':
        from . import backup
        try:
            backup.restore(a.file, a.path or a.dir or os.environ.get('ELEVENDASH_HOME') or os.getcwd(), pack=False)
            ws = workspace.find(a.path or a.dir)
            do_build(ws)
            do_site(ws)
            do_pack(ws)
        except (OSError, ValueError) as e:
            print(f'elevendash restore: {e}', file=sys.stderr)
            return 1
        return 0
    try:
        ws = workspace.find(a.dir)
    except workspace.NotAWorkspace as e:
        print(e, file=sys.stderr)
        return 2
    try:
        if a.cmd == 'fetch':
            return 0 if do_fetch(ws, a.quest) is not None else 1
        if a.cmd == 'import':
            got = fetch.from_files(a.paths, ws.logs)
            print(f'{len(got)} log file(s) copied into {ws.logs}.')
            return 0
        if a.cmd == 'build':
            do_build(ws, a.verbose)
            return 0
        if a.cmd == 'report':
            do_report(ws)
            return 0
        if a.cmd == 'site':
            do_site(ws, a.out, not a.no_videos, theme=a.theme, lang=a.lang)
            return 0
        if a.cmd == 'config':
            return do_config(ws, a.pairs)
        if a.cmd == 'diagnose':
            from . import diagnose, health
            path, text = diagnose.write(ws, read=not a.quick)
            print(text)
            print(f'Written to {path}. Read it, then paste it into your report: {health.ISSUES}')
            return 0
        if a.cmd == 'backup':
            from . import backup
            path, n = backup.make(ws, a.out)
            print(f'Backup: {path} ({n["logs"]} log file(s), {n["bytes"] // 1024:,} KB)')
            print('It holds your game logs, and they hold your Eleven and Meta account tokens: keep it on your own drives,')
            print('and never send or post it. On the other computer: elevendash restore <this file> <a new folder>.')
            return 0
        if a.cmd == 'export':
            from . import export
            got = export.write(ws.build, a.out or os.path.join(ws.root, 'export'), a.format)
            print(f'Export: {got["dir"]} ({", ".join(got["files"])})')
            print('  ' + ', '.join(f'{n:,} {k}' for k, n in got['rows'].items()) + '. Match data only: no log lines, tokens or account details.')
            return 0
        if a.cmd == 'coach':
            from . import coach
            if a.out == '-':
                print(coach.brief(ws.build, a.length, ws.root))
                return 0
            if a.out:
                text = coach.brief(ws.build, a.length, ws.root)
                with open(a.out, 'w', encoding='utf-8', newline='\n') as f:
                    f.write(text)
                print(f'Coaching brief, {a.length}: {os.path.abspath(a.out)} ({len(text.split()):,} words). It is not kept: '
                      'elevendash plan checks answers against kept briefs only. Match data only: no log lines, tokens or '
                      'account details.')
                return 0
            got = coach.latest(ws.root, ws.build, keep=True, length=a.length)
            print(f'Coaching brief, {a.length}, up to the match that ended {got["stamp"]}: {got["file"]} ({got["words"]:,} words).')
            bk = got['books']
            if bk['mode'] == 'own':
                print('It asks your AI to name the book and page from the books it has (elevendash books mode).')
            elif bk['passages']:
                print(f"It holds {bk['passages']} passages from your {bk['books']} book(s): pasting it gives them to your AI.")
            print('Paste all of it into your own AI chat, then give its answer to elevendash plan (or paste it into the app,')
            print('under Coaching). Match data only: no log lines, tokens or account details.')
            return 0
        if a.cmd == 'plan':
            if a.history:
                return do_plan_history(ws)
            from . import coach, plans
            text = sys.stdin.read() if a.file in (None, '-') else open(a.file, encoding='utf-8').read()
            try:
                named = plans.read(text).get('brief')
            except ValueError:
                named = None
            b = (coach.kept(ws.root, named) if isinstance(named, str) else None) or coach.kept(ws.root)
            if b is None:
                print('No brief is kept yet: make one with elevendash coach, give it to your AI, then check its answer.')
                return 1
            got = plans.check(text, b)
            print(f'Checked against {b["brief"]}: ' + ('it passes.' if got['ok'] else f'{len(got["errors"])} problem(s).'))
            for w in got['warnings']:
                print('  warning: ' + w)
            if got['plan'] is not None and (got['ok'] or a.keep):
                rec = plans.keep(ws.root, got['plan'], b, got)
                print(f'Kept as {rec["id"]} in {plans.FILE}.')
                try:
                    shown = plans.to_build(ws.root, ws.build)
                except Exception as e:      # the plan is kept; the next build tries the page again
                    shown = None
                    print(f'It could not be added to the dashboard now ({type(e).__name__}); the next build tries again.')
                if shown:
                    print('The Training plan shows it, and the ball machine manager picks its items, once the dashboard is drawn '
                          'again (elevendash site).')
            if not got['ok']:
                print('\nPaste this back to your AI:\n')
                print(got['fix'])
                return 1
            return 0
        if a.cmd == 'ask':
            return do_ask(ws, a)
        if a.cmd == 'books':
            return do_books(ws, a)
        if a.cmd == 'share':
            if not (a.last or a.since or a.until or a.match):
                print('elevendash share: say which matches: --last N (sessions), --from DATE [--to DATE], or --match KEY', file=sys.stderr)
                return 2
            do_share(ws, share_keys(ws, a.last, a.since, a.until, a.match), a.out, theme=a.theme, lang=a.lang)
            return 0
        if a.cmd == 'machine':
            return do_machine(ws, a.put, a.undo, a.out, a.item)
        if a.cmd == 'export-logs':
            do_export_logs(ws, a.keep, a.log, a.out)
            return 0
        if a.cmd == 'pdf':
            from .pdf import make_pdf
            need_data(ws)
            out = a.out or os.path.join(ws.site, 'report.pdf')
            c = ws.config()
            make_pdf(ws.build, out, videos=False, theme=a.theme or c.get('theme', 'dark'), lang=a.lang or c.get('lang', 'en'))
            print(f'PDF: {out} ({os.path.getsize(out) // 1024:,} KB)')
            return 0
        if a.cmd == 'update':
            if a.offline:
                print('Offline: using the logs already in the workspace.')
            else:
                try:
                    do_fetch(ws, a.quest, pack=False)       # read first: compressed after the dashboard is written
                except fetch.QuestUnreachable as e:
                    print(e)
                    print('Going on with the logs already in the workspace.')
            do_build(ws)
            print()
            do_report(ws)
            print()
            do_site(ws, None, not a.no_videos)
            do_pack(ws)
            return 0
    except fetch.QuestUnreachable as e:
        print(e, file=sys.stderr)
        return 1
    except (FileNotFoundError, ValueError, RuntimeError) as e:
        print(f'elevendash: {e}', file=sys.stderr)
        return 1
    return 0
