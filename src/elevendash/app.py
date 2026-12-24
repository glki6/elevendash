"""elevendash app: your dashboard in your own browser, with an Import button.

`elevendash app` starts a small web server on this computer only (127.0.0.1) and opens the dashboard in your default
browser. A bar above the dashboard imports new logs: from the Quest over Wi-Fi (the same two read-only requests as
`elevendash fetch`), or from log files you pick. Then it rebuilds the data and the page reloads with your new session.
The new logs are compressed after that, in the background at the lowest priority (pack_soon), so an import never
waits for it; anything that reads the logs stops it first (logs_held).
Nothing is hosted anywhere and nothing leaves this computer, except those reads from your own Quest and, when you
press Write to the Quest or Put back, the game's ball machine file written back there (see machine_edit); and, if you set
a speech server for the trainer, the tips' text sent to it to be read out (speech.py); and, if you connect your own AI
for coaching, the brief (and the fix message, when its answer needs one) sent to it (model.py).

The server answers only this computer, only pages it served itself (a per-run key in the page; requests from other
websites are refused), and stops on its own a while after the last dashboard tab is closed. Starting it again while it
runs just opens the browser on the running one; Restart the app (Settings) stops it and starts a new one on the same port,
and the open page reloads. Match notes are kept in the workspace (notes.json), not in the browser.

With the phone link on (Settings › Open on my phone), a second server listens on this computer's Tailscale address and asks for
the phone key on every request; see "the phone, over Tailscale" below.
"""
import contextlib
import datetime
import hashlib
import http.server
import ipaddress
import json
import os
import re
import secrets
import shutil
import socket
import socketserver
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import webbrowser

from . import (__version__, backup, books, cli, coach, export, facts, fetch, health, logstore, machine, model, patches,
               plans, practice, progress, qr, report, speech, trainer, workspace)
from .page import CHINESE, LANGS, THEMES, shown_lang
from .site import ICON, TITLE, tokens_css
from .page import look as read_look

PORT = 8737                    # the usual port, so the address (and what the browser keeps for it) stays the same
IDLE_EXIT = 20 * 60            # seconds without a request from an open page before the server stops
MAX_LOG = 200 << 20            # the largest log file an upload may carry
MAX_NOTES = 4 << 20
STATE = '.app.json'            # in the workspace: the port of the running app, so a second start finds it
NOTES = 'notes.json'
RESTORE = '.restore.zip'       # an uploaded backup waits here until the restore job unpacks it
MAX_BACKUP = 16 << 30
FOLDERS = ('backups', 'export', 'export/coaching', 'export/logs', 'share', 'diagnose')  # what Open folder may open besides the workspace
MACHINE_BACKUPS = os.path.join('backups', 'ball-machine')    # the Quest's ball machine file as it was before each put
MACHINE_USED = 'put-back'                                     # under it: backups an Undo has put back, and what they replaced
MACHINE_SEEN = 'in-game.json'   # under it: what the Quest's ball machine file held when the app last read or wrote it
REPORT = '.import.json'        # in the workspace: the logs the last build could not read as usual, and why
INCOMING = '.incoming'         # uploaded logs wait here until the import job copies them in
BOOK_UPLOAD = '.upload'        # in the books folder: an uploaded book waits here until the book job reads it in
APP_NAME = 'Eleven Dashboard'
ASK_FIXES = 1                  # Ask my AI: how many times the fix message goes back to the AI before the player sees it
ASK_DATA_WAIT = 600            # seconds an answer waits for an import to end before it is checked
SETTINGS = {'hand': ('auto', 'right', 'left'), 'theme': THEMES, 'lang': LANGS,
            'trainer_every': trainer.EVERY}       # how often the trainer looks at the Quest's log, in seconds


def _same(given, key):
    """A key compared in constant time, as bytes: a header or cookie with letters outside ASCII is simply wrong."""
    return secrets.compare_digest(str(given).encode('utf-8', 'surrogateescape'), str(key).encode('utf-8', 'surrogateescape'))


def default_home():
    """Where the app keeps its data when no workspace is named: Documents/elevendash, else ~/elevendash."""
    docs = os.path.join(os.path.expanduser('~'), 'Documents')
    return os.path.join(docs if os.path.isdir(docs) else os.path.expanduser('~'), 'elevendash')


def pick_workspace(explicit=None):
    """The workspace named by --dir (made if new), else ELEVENDASH_HOME or the current folder when either is one,
    else the default folder (made if new). The app never needs a terminal, so it never stops for want of a folder."""
    if explicit:
        return workspace.init(explicit)
    for root in (os.environ.get('ELEVENDASH_HOME'), os.getcwd()):
        if root and os.path.isfile(os.path.join(root, workspace.CONFIG)):
            return workspace.Workspace(root)
    return workspace.init(os.environ.get('ELEVENDASH_HOME') or default_home())


def lower_priority():
    """The server stays responsive while the build thread runs at the lowest priority (lower_build_thread)."""
    if os.name == 'nt':
        try:
            import ctypes
            k = ctypes.windll.kernel32
            k.SetPriorityClass(k.GetCurrentProcess(), 0x4000)      # BELOW_NORMAL_PRIORITY_CLASS
        except Exception:
            pass
    else:
        try:
            os.nice(10)
        except (AttributeError, OSError):
            pass


def lower_build_thread():
    if os.name == 'nt':
        try:
            import ctypes
            k = ctypes.windll.kernel32
            k.SetThreadPriority(k.GetCurrentThread(), -15)          # THREAD_PRIORITY_IDLE
        except Exception:
            pass


BUILDING = 'the dashboard is being built: pick again when it is done'       # to a pick that comes during a job
# What a job that failed says in the app. The technical line goes to the job's details, for a bug report.
FAILED = {
    '': 'Something went wrong. The details are below; Settings › Report for a bug makes a report to send.',
    'quest': 'The import stopped partway. Your logs are safe; try Import new logs again. The details are below.',
    'files': 'Those files could not be read in. Your other logs are safe. The details are below.',
    'rebuild': 'The dashboard could not be rebuilt. Your logs are safe. The details are below.',
    'update': 'The dashboard could not be built again for this version. Your logs are safe. The details are below.',
    'patches': 'The level could not be worked out again. Your logs are safe. The details are below.',
    'site': 'The dashboard could not be redrawn. Your logs are safe. The details are below.',
    'restore': 'The backup could not be restored. The details are below.',
    'share': 'A dashboard of those matches could not be built. Try picking a few more matches.',
    'logs': 'The logs could not be exported. Your logs are safe. The details are below.',
    'book': 'The book could not be read in. Your other books are safe. The details are below.',
}
LOG_TIME = re.compile(r'^ALL-(\d{2})\.(\d{2})\.(\d{4})\.(\d{1,2})\.(\d{2})\.(\d{2})\.(AM|PM)\.log$')
LOG_JOBS = ('quest', 'files', 'rebuild', 'update', 'restore', 'logs')     # jobs that read or write the logs folder


class AskStopped(Exception):
    """Ask my AI was stopped while it waited (App.ask_stop)."""


def _sentence(text):
    """'that is not a backup' -> 'That is not a backup.'"""
    t = text.strip()
    return (t[:1].upper() + t[1:] + ('' if t.endswith(('.', '!', '?')) else '.')) if t else t


def _plain_exit(kind, text):
    """The command line's message for a failed job, in the app's words: no commands to run, no --help."""
    if text.startswith('None of those matches'):
        return 'None of the matches you picked are in your data any more. Reload the page and pick again.'
    if text.startswith('No game logs'):
        return 'There are no game logs yet. Import some first.'
    if text.startswith('No match data'):
        return 'There is no match data yet. Import some logs first.'
    return FAILED.get(kind, FAILED[''])


class Job:
    """The one import or rebuild that may run at a time, and what it said."""

    def __init__(self):
        self.lock = threading.Lock()
        self.busy = False
        self.kind = ''
        self.lines = []
        self.result = None          # {ok, code, changed, headline, message}
        self.seq = 0                # counts finished jobs, so a page sees that one ended
        self.done = None            # how much of it is done, 0 to 100, for a job that says so (patches)

    def say(self, line=''):
        with self.lock:
            self.lines.append(str(line))
            del self.lines[:-200]

    def reached(self, share):
        with self.lock:
            self.done = max(self.done or 0, int(100 * share))

    def view(self):
        with self.lock:
            return {'busy': self.busy, 'kind': self.kind, 'done': self.done, 'lines': self.lines[-40:], 'result': self.result, 'seq': self.seq}


class Stale(ValueError):
    """The ball machine changes asked to be written are no longer what the page showed: it shows them again."""


class App:
    def __init__(self, ws, port=PORT, idle_exit=IDLE_EXIT, open_browser=True):
        self.ws = ws
        self.port = port
        self.idle_exit = idle_exit
        self.open_browser = open_browser
        self.token = secrets.token_urlsafe(24)
        self.job = Job()
        self.held = None            # {logs, built, matches} as last counted (status)
        self.redraw = False         # draw the saved dashboard again when the redraw running ends (_plan_page)
        self.seen = time.monotonic()
        self.report = self._read_report()
        self.server = None
        self.page_cache = (None, None)       # (mtime, html)
        self.phone_server = None
        self.phone_where = {}
        self.phone_port = 0
        self.phone_error = ''
        self.phone_lock = threading.Lock()
        self.phone_trying = False
        self.stopping = False
        self.restart = False         # Restart the app: run() starts a new one once this one has let go of its port
        self.machine_lock = threading.Lock()
        self.plan_lock = threading.Lock()       # plans.json: one write at a time
        self.notes_lock = threading.Lock()      # notes.json: the same, and no read during one
        # Ask my AI (model.py): the brief sent to the player's own AI in the background, its answer checked (ask_start)
        self.ask_lock = threading.Lock()
        self.asking = {'busy': False, 'stage': '', 'seq': 0, 'run': 0, 'started': 0.0, 'length': '', 'result': None}
        # compressing the logs in the background (pack_soon); held by whatever reads the logs meanwhile (logs_held)
        self.pack_lock = threading.Lock()
        self.pack_stop = threading.Event()
        self.packing = False
        # the trainer (trainer.py): off until a page turns it on; reads the Quest's log while on
        self.trainer = trainer.Trainer(ws, lambda: ws.config().get('quest'), lambda: ws.config().get('hand'),
                                       every_of=lambda: ws.config().get('trainer_every', trainer.EVERY[0]))

    # ---- jobs -------------------------------------------------------------------------------------------------
    def start_job(self, kind, **kw):
        with self.job.lock:
            if self.job.busy:
                return False
            self.job.busy, self.job.kind, self.job.lines, self.job.result, self.job.done = True, kind, [], None, None
        threading.Thread(target=self._run, args=(kind, kw), daemon=True, name='elevendash-job').start()
        return True

    def _run(self, kind, kw):
        if kind != 'patches':       # the player is waiting for that one, on the page it changes
            lower_build_thread()
        say = self.job.say
        result = {'ok': True, 'code': 'done', 'changed': False, 'headline': [], 'message': ''}
        held = kind in LOG_JOBS and self._hold_logs()
        try:
            if kind == 'quest':
                result.update(self._import_quest(say))
            elif kind == 'files':
                result.update(self._import_files(say))
            elif kind in ('rebuild', 'update'):
                self._rebuild(say)
                result['changed'] = True
            elif kind == 'patches':
                self._pick(kw['picks'], say)
                result['changed'] = True
            elif kind == 'restore':
                result.update(self._restore(say))
            elif kind == 'share':
                say('Building a dashboard of the matches you picked ...')
                path, n = cli.do_share(self.ws, kw['keys'], say=say)
                result.update(code='shared', file=path, n=n)
            elif kind == 'site':
                cli.do_site(self.ws, say=say)
                while self.redraw:
                    self.redraw = False
                    cli.do_site(self.ws, say=say)
                result['changed'] = not kw.get('quiet')        # quiet: the open page already has what changed
            elif kind == 'logs':
                path, n = cli.do_export_logs(self.ws, kw['keep'], kw['names'], say=say, lang=kw.get('lang'))
                result.update(code='logs', file=path, n=n, keep=kw['keep'])
            elif kind == 'book':
                result.update(self._add_book(say, kw['path'], kw['name']))
        except fetch.QuestUnreachable as e:
            result.update(ok=False, code='unreachable', message=str(e))
        except ValueError as e:                         # a file that is not a backup, and the like: already plain words
            result.update(ok=False, code='error', message=_sentence(str(e)))
        except SystemExit as e:                         # the command line's own words, which name commands to run
            say(str(e))
            result.update(ok=False, code='error', message=_plain_exit(kind, str(e)))
        except Exception as e:
            say(f'{type(e).__name__}: {e}')             # kept in the details, for a bug report
            result.update(ok=False, code='error', message=FAILED.get(kind, FAILED['']))
        finally:
            if held:
                self.pack_lock.release()
        if kind in LOG_JOBS:
            self.pack_soon()            # the dashboard is built: now the logs just copied in are compressed
        if result['ok'] and result['changed'] and kind in ('quest', 'files', 'restore', 'update') and not self.match_count():
            # logs that hold no finished match yet: no dashboard to show, so the welcome screen stays and says why
            result.update(changed=False, code='no_matches')
        if result['ok'] and result['changed']:
            result['headline'] = self.headline()
        if result['message']:
            say(result['message'])
        with self.job.lock:
            self.job.busy = False
            self.job.result = result
            self.job.seq += 1

    # ---- compressing the logs, after the dashboard is up ------------------------------------------------------------
    def pack_soon(self):
        """Compress the logs left plain by an import (and any kept as .gz by 1.2) in a background thread at the
        lowest priority. One at a time; a stopped one goes on at the next call, from the log it was on."""
        if self.stopping or not logstore.to_pack(self.ws.logs):
            return
        if not self.pack_lock.acquire(blocking=False):  # packing already, or something is reading the logs
            return
        self.packing = True             # set here, so the status never shows a gap between a job and its packing
        threading.Thread(target=self._pack, daemon=True, name='elevendash-pack').start()

    def _pack(self):
        """Runs holding pack_lock, which pack_soon took for it."""
        try:
            lower_build_thread()
            logstore.compress_all(self.ws.logs, stop=self.pack_stop.is_set)
        except Exception:
            pass                # a log that could not be compressed stays plain, and is read just the same
        finally:
            self.packing = False
            self.pack_lock.release()

    def _hold_logs(self):
        """Stop the packing (it leaves the log it is on as it was, within a chunk) and keep it stopped until pack_lock
        is released. Returns True."""
        self.pack_stop.set()
        self.pack_lock.acquire()
        self.pack_stop.clear()
        return True

    @contextlib.contextmanager
    def logs_held(self):
        """For anything outside a job that reads the logs folder (a backup, a bug report): no packing meanwhile."""
        self._hold_logs()
        try:
            yield
        finally:
            self.pack_lock.release()

    def _rebuild(self, say):
        problems = cli.do_build(self.ws, say=say)
        self.report = {'at': datetime.datetime.now().isoformat(timespec='seconds'), 'problems': health.pairs(problems)}
        try:
            with open(os.path.join(self.ws.root, REPORT), 'w', encoding='utf-8', newline='\n') as f:
                json.dump(self.report, f, ensure_ascii=False, indent=1)
        except OSError:
            pass                # the report still shows until the app stops
        cli.do_site(self.ws, say=say)

    def _read_report(self):
        try:
            with open(os.path.join(self.ws.root, REPORT), encoding='utf-8') as f:
                v = json.load(f)
            ok = isinstance(v, dict) and isinstance(v.get('problems'), dict)
            return {'at': str(v.get('at', '')), 'problems': v['problems']} if ok else None
        except (OSError, ValueError):
            return None

    def _after_copy(self, got, say):
        if got:
            self.ws.set(last_import=datetime.datetime.now().isoformat(timespec='seconds'))
        if got or (cli.log_count(self.ws) and not self.built()):
            self._rebuild(say)
            return {'changed': True, 'new': len(got)}
        return {'changed': False, 'new': 0, 'code': 'nothing'}

    def _import_quest(self, say):
        got = cli.do_fetch(self.ws, None, say, pack=False)      # read first; pack_soon compresses them after
        if got is None:
            return {'ok': False, 'code': 'need_quest', 'message': 'No Quest address yet.'}
        return self._after_copy(got, say)

    def _import_files(self, say):
        inbox = os.path.join(self.ws.root, INCOMING)
        try:
            got = fetch.from_files([inbox], self.ws.logs, say, pack=False) if os.path.isdir(inbox) else []
        finally:
            shutil.rmtree(inbox, ignore_errors=True)
        return self._after_copy(got, say)

    # ---- your data: backup, restore, export -------------------------------------------------------------------
    def make_backup(self):
        if self.job.busy:
            raise ValueError('an import is running; back up when it is done')
        with self.logs_held():
            path, n = backup.make(self.ws)
        self.pack_soon()
        return dict(n, file=path)

    def make_diagnose(self):
        if self.job.busy:
            raise ValueError('an import is running; make the report when it is done')
        from . import diagnose
        with self.logs_held():
            path, text = diagnose.write(self.ws)
        self.pack_soon()
        return {'file': path, 'text': text}

    def logs_view(self):
        """The logs an export can hold, newest first: name, when it was started (from its name) and its size."""
        rows = []
        for name, path in logstore.files(self.ws.logs).items():
            m = LOG_TIME.match(name)
            if not m:
                continue
            mo, d, y, h, mi, s, ap = m.groups()
            hour = int(h) % 12 + (12 if ap == 'PM' else 0)
            try:
                when = datetime.datetime(int(y), int(mo), int(d), hour, int(mi), int(s)).isoformat()
                size = logstore.size(path)
            except (ValueError, OSError):
                continue
            rows.append({'name': name, 'when': when, 'bytes': size})
        rows.sort(key=lambda r: r['when'], reverse=True)
        return {'logs': rows}

    def export_logs(self, body):
        keep, names, lang = body.get('keep', 'game'), body.get('logs'), body.get('lang')
        if keep not in ('game', 'dashboard', 'full'):
            raise ValueError('keep must be game, dashboard or full')
        if names is not None and (not isinstance(names, list) or not names or len(names) > 10000
                                  or not all(isinstance(n, str) and fetch.LOG_NAME.match(n) for n in names)):
            raise ValueError('pick some logs first')
        return self.start_job('logs', keep=keep, names=names, lang=shown_lang(lang))

    def make_export(self, fmt, lang=None):
        if not self.built():
            raise ValueError('there is no match data to export yet')
        if fmt == 'coach':      # the coaching brief, kept in export/coaching with the facts it gives
            return self.coach_brief(keep=True)
        return export.write(self.ws.build, os.path.join(self.ws.root, 'export'), fmt)

    # ---- coaching with the player's own AI: the brief to copy, and the plan pasted back (coach.py, plans.py) -------
    def coach_brief(self, keep=False, remote=False, length=None):
        """The brief for the data as it is now, at the length picked (coach.latest). keep=True writes it, with the
        facts it gives, to export/coaching. The phone gets no paths."""
        self._coach_ready()
        got = coach.latest(self.ws.root, self.ws.build, keep, length if length in coach.LENGTHS else coach.LENGTH)
        if remote:
            got.pop('file', None)
        return got

    def coach_view(self, length=None, remote=False):
        """What the Coaching section shows: the brief at the length picked, how long each length is (so the player can
        pick before copying), and the plans kept. Writes nothing."""
        self._coach_ready()
        length = length if length in coach.LENGTHS else coach.LENGTH
        return {'length': length, 'lengths': list(coach.LENGTHS), 'sizes': coach.sizes(self.ws.root, self.ws.build),
                'brief': self.coach_brief(remote=remote, length=length), **self.plans_view()}

    def plans_view(self):
        """The plans kept and still used, newest first, each with how its targets went on the matches since; and the
        follow-up (history): every plan kept, stopped ones too, newest first, with what it asked, the practice of it
        the logs show and how its targets went in its own time, match by match (plans.track)."""
        with self.plan_lock:
            every = plans.load(self.ws.root)
        recs = plans.active(every)
        ready = bool(every) and self.built()
        rows = [r for r in facts.shots(self.ws.build) if r.get('vs') == 'AI'] if ready else []
        return {'plans': [dict(r, progress=plans.follow_up(r, rows)) for r in reversed(recs)],
                'history': plans.track(every, rows, practice.rows(self.ws.build) if ready else None)}

    def check_plan(self, body, sent=None):
        """An AI's answer pasted back: read, checked against the kept brief it names (else the newest kept brief),
        and kept when it passes, or when the player asks to keep it anyway (keep: true). Returns plans.check's
        {'ok', 'errors', 'warnings', 'notes', 'fix', 'plan'} with the brief it was checked against, a note when that
        was not the brief it named, and kept: the new plan's id or None. sent: the brief the app itself sent the AI
        (Ask my AI), which is the one it answers whatever it names."""
        self._coach_ready()
        text = body.get('text')
        if not isinstance(text, str) or not text.strip():
            raise ValueError("paste your AI's answer first")
        try:
            named, readable = plans.read(text).get('brief'), True
        except ValueError:
            named, readable = None, False
        b = coach.kept(self.ws.root, named) if isinstance(named, str) else None
        note = ''
        if sent is not None and (b is None or b['brief'] != sent):
            b = coach.kept(self.ws.root, sent)
            if b is None:
                raise ValueError('the brief sent to your AI is no longer kept')
            if isinstance(named, str) and named != sent:
                note = f"The plan names the brief {named[:60]}, but it was sent {sent}, so it was checked against that."
        if b is None:
            b = coach.kept(self.ws.root)
            if b is None:
                raise ValueError('copy a brief first: a plan is checked against the facts its brief gave')
            if isinstance(named, str):
                note = (f"The plan names the brief {named[:60]}, which is not kept here, so it was checked against the "
                        f"newest brief, {b['brief']}.")
            elif readable:
                note = f"The plan names no brief, so it was checked against the newest brief, {b['brief']}."
        got = plans.check(text, b)
        got.update(brief=b['brief'], stamp=b.get('stamp'), note=note, kept=None)
        if got['plan'] is not None and (got['ok'] or body.get('keep') is True):
            with self.plan_lock:
                rec = plans.keep(self.ws.root, got['plan'], b, got)
            try:
                folder = os.path.join(self.ws.root, coach.FOLDER)
                os.makedirs(folder, exist_ok=True)
                with open(os.path.join(folder, f"plan-{rec['id']}-{rec['created'][:10]}.md"), 'w', encoding='utf-8', newline='\n') as f:
                    f.write(plans.markdown(rec))
            except Exception:
                pass            # the plan is kept in plans.json; the Markdown copy is only for reading
            got['kept'] = rec['id']
            got['page'] = self._plan_page()
        return got

    def withdraw_plan(self, rid):
        if self.data_busy():
            raise ValueError('an import is running; try again when it is done')
        with self.plan_lock:
            plans.withdraw(self.ws.root, str(rid))
        view = self.plans_view()
        view['page'] = self._plan_page()
        return view

    # ---- Ask my AI: the brief sent to the player's own AI, connected in Coaching (model.py) ----------------------
    def ask_start(self, length=None):
        """Send the brief, at the length picked, to the AI connected in Ask your own AI, in the background:
        kept first, as Copy keeps it; the answer checked as if pasted (check_plan) and kept when it passes. When it
        does not, the fix message goes back to the AI once, in the same conversation, as the player would paste it.
        False when an ask is running already."""
        if not self.ws.config().get('ai_url'):
            raise ValueError('connect your AI first: Ask your own AI › Connect your AI, on the computer')
        self._coach_ready()
        length = length if length in coach.LENGTHS else coach.LENGTH
        with self.ask_lock:
            if self.asking['busy']:
                return False
            self.asking['run'] += 1
            self.asking.update(busy=True, stage='brief', result=None, started=time.time(), length=length)
            run = self.asking['run']
        threading.Thread(target=self._ask, args=(run, length), daemon=True, name='elevendash-ask').start()
        return True

    def _ask(self, run, length):
        def stage(s):           # stopped meanwhile (ask_stop): no further request, and nothing kept
            with self.ask_lock:
                if self.asking['run'] != run:
                    raise AskStopped
                self.asking['stage'] = s

        def check(answer):
            for _ in range(ASK_DATA_WAIT):      # an import started meanwhile: check once it is done
                if not self.data_busy():
                    break
                time.sleep(1)
            stage('checking')
            return self.check_plan({'text': answer}, sent=b['name'])
        result = {'error': 'Asking your AI stopped unexpectedly'}
        try:
            b = self.coach_brief(keep=True, length=length)
            answer, rounds, got = model.conversation(self.ws.config(), b['text'], check, ASK_FIXES, stage)
            got.update(answer=answer, rounds=rounds, sent=b['name'])
            result = got
        except AskStopped:
            return
        except model.ModelError as e:
            result = {'error': str(e)}
        except (ValueError, OSError) as e:
            result = {'error': _sentence(str(e))}
        except Exception as e:      # noqa: BLE001 (the page must hear that it ended, whatever happened)
            result = {'error': f'Asking your AI went wrong ({type(e).__name__})'}
        finally:
            with self.ask_lock:
                if self.asking['run'] == run:   # not stopped meanwhile
                    self.asking.update(busy=False, stage='', result=result)
                    self.asking['seq'] += 1

    def ask_stop(self):
        """Stop waiting for the AI: the page is free again at once, and whatever it answers later is dropped."""
        with self.ask_lock:
            if self.asking['busy']:
                self.asking['run'] += 1
                self.asking.update(busy=False, stage='', result={'stopped': True})
                self.asking['seq'] += 1
        return self.ask_view()

    def ask_view(self, result=True, remote=False):
        """Where an ask is: {'busy', 'stage', 'seq', 'seconds', 'length'} and, unless result=False, the last one's
        result: check_plan's, with the AI's 'answer', 'rounds' (1, or 2 after a fix) and the brief 'sent'; or
        {'error'}; or {'stopped': True}. The phone is not told the AI's address, in an error either."""
        with self.ask_lock:
            a = self.asking
            v = {'busy': a['busy'], 'stage': a['stage'], 'seq': a['seq'], 'length': a['length'],
                 'seconds': round(time.time() - a['started']) if a['busy'] else 0}
            if result:
                v['result'] = a['result']
        r = v.get('result')
        if remote and isinstance(r, dict) and r.get('error'):
            host, e = model.host_of(self.ws.config().get('ai_url')), r['error']
            if host:
                e = e.replace(f' at {host}', '').replace(host, 'it')
            # the address it had when it failed, if it was changed since
            v['result'] = dict(r, error=self.hide(re.sub(r'^(Your AI|The server) at \S+', r'\1', e, count=1)))
        return v

    def ai_try(self):
        """Save and try: a one-line question to the AI connected, to show the address, the model and the key work."""
        if not self.ws.config().get('ai_url'):
            raise ValueError('enter the address of your AI first')
        try:
            return {'ok': True, 'reply': model.check(self.ws.config())}
        except model.ModelError as e:
            return {'ok': False, 'error': str(e)}

    def _plan_page(self):
        """After a plan is kept or stopped: the newest plan still used goes into build/ai_plan.json and the saved
        dashboard is redrawn with it, quietly (the open page takes the rows returned, dash.setData). [] for none; None
        when the page could not take it now (the plan is kept all the same, so this never fails a paste or a stop)."""
        if not self.built():
            return []
        for wait in (0.3, None):
            try:
                with self.plan_lock:
                    rows = plans.to_build(self.ws.root, self.ws.build)
                break
            except OSError:         # the file open in a redraw for a moment (Windows); the next build writes it
                if wait is None:
                    return None
                time.sleep(wait)
            except Exception:       # a plan the page cannot show: Coaching still lists it, and the next build tries again
                return None
        if not self.start_job('site', quiet=True):
            self.redraw = True      # a redraw is running: it draws again when done, with this plan
        return rows

    def _coach_ready(self):
        if not self.built():
            raise ValueError('there is no match data yet')
        if self.data_busy():
            raise ValueError('an import is running; try again when it is done')

    def data_busy(self):
        """A job that changes the match data is running: an import, a rebuild or a restore. A redraw of the saved
        dashboard alone (after a plan is kept or stopped) changes none of it, and nor does reading in a book."""
        with self.job.lock:
            return self.job.busy and self.job.kind not in ('site', 'book')

    # ---- your coaching books (books.py): on the computer only ---------------------------------------------------
    def books_view(self):
        """The books added and how the brief brings them in: {'books': [...], 'mode', 'pdf', 'formats'}."""
        keep = ('id', 'title', 'author', 'language', 'format', 'file', 'added', 'passages', 'words', 'pages')
        return {'books': [{k: b.get(k) for k in keep} for b in books.listing(self.ws.root)], 'mode': books.mode(self.ws.root),
                'pdf': books.pdf_ok(), 'formats': sorted(books.FORMATS), 'most_mb': books.MAX_BYTES >> 20}

    def receive_book(self, name, stream, length):
        """A book picked in Settings: kept in the books folder until the book job reads it in. Returns its path."""
        name = os.path.basename(str(name or '')).strip()
        ext = os.path.splitext(name)[1].lower()
        why = ('a book must be EPUB, PDF, Markdown (.md) or text (.txt)' if ext not in books.FORMATS
               else 'a PDF book needs the pypdf package (pip install pypdf); or add it as EPUB or text' if ext == '.pdf' and not books.pdf_ok()
               else 'that file is empty' if length <= 0
               else f'that file is larger than {books.MAX_BYTES >> 20} MB, too large for a book' if length > books.MAX_BYTES
               else 'something else is running; try again when it is done' if self.job.busy else '')
        if why:
            left = min(max(length, 0), books.MAX_BYTES)       # read what was sent, so the browser gets the answer
            while left:
                chunk = stream.read(min(left, 1 << 20))
                if not chunk:
                    break
                left -= len(chunk)
            raise ValueError(why)
        d = books.folder(self.ws.root)
        os.makedirs(d, exist_ok=True)
        dest = os.path.join(d, BOOK_UPLOAD + ext)
        left = length
        with open(dest + '.part', 'wb') as out:
            while left:
                chunk = stream.read(min(left, 1 << 20))
                if not chunk:
                    break
                out.write(chunk)
                left -= len(chunk)
        if left:
            os.remove(dest + '.part')
            raise ValueError('upload cut short')
        os.replace(dest + '.part', dest)
        return dest

    def _add_book(self, say, path, name):
        try:
            info = books.add(self.ws.root, path, name=name, say=say)
        finally:
            if os.path.exists(path):
                os.remove(path)
        return {'code': 'book', 'title': info['title'], 'passages': info['passages']}

    def books_action(self, body):
        """Remove a book, change its title, author or language, or say how the brief brings the books in."""
        action = body.get('action')
        if action == 'mode':
            if body.get('mode') not in books.MODES:
                raise ValueError('mode must be passages or own')
            self.ws.set(**{books.SETTING: body['mode']})
        elif action in ('remove', 'edit'):
            if self.job.busy and self.job.kind == 'book':
                raise ValueError('a book is being read in; try again when it is done')
            if action == 'remove':
                books.remove(self.ws.root, body.get('id'))
            else:
                fields = {k: body[k] for k in ('title', 'author', 'lang') if isinstance(body.get(k), str)}
                books.edit(self.ws.root, body.get('id'), **fields)
        else:
            raise ValueError('action must be mode, remove or edit')
        return self.books_view()

    # ---- the ball machine: the training plan's presets on the Quest -------------------------------------------
    # The game reads its ball machine file (settings/BallLauncherSettings.json) when it starts. Put reads the file on
    # the Quest, keeps it in backups/ball-machine, adds the plan's presets (machine.merge) and writes it back through
    # File Sharing, then reads it back. Undo writes back the newest copy kept. Both only on a button press, on the
    # computer only, never during an import.
    def _plan_rows(self):
        """(the plan's items and the combos, their ball machine rows): what can be put on the ball machine. ValueError for a
        build made before 2.1, whose rows (one per spin kind of six fixed items) would read as combos."""
        if os.path.exists(os.path.join(self.ws.build, 'plan.json')) and facts.built_before(self.ws.build):
            raise ValueError(facts.OLD_BUILD)
        out = []
        for name in ('plan', 'plan_combos', 'plan_machine'):
            try:
                with open(os.path.join(self.ws.build, name + '.json'), encoding='utf-8') as f:
                    out.append(json.load(f).get('rows') or [])
            except (OSError, ValueError, AttributeError):
                out.append([])
        return out[0] + out[1], out[2]

    def _machine_host(self):
        host = self.ws.config().get('quest')
        if not host:
            raise ValueError("No Quest address yet: enter it in Settings first.")
        if self.data_busy():
            raise ValueError('an import is running; try again when it is done')
        return host

    def _machine_kept(self):
        d = os.path.join(self.ws.root, MACHINE_BACKUPS)
        try:
            names = sorted(n for n in os.listdir(d) if re.fullmatch(r'BallLauncherSettings-\d{8}-\d{6}\.json', n))
        except OSError:
            names = []
        return d, names

    @staticmethod
    def _seen_of(data, written):
        """What a ball machine file (bytes) holds, as the page lists it (machine.inventory), with when (at) and whether
        the app wrote it (the game takes a written file only when Eleven starts again), and the file itself (file, and
        its sha256), which the player's changes are made on. Worked out before a write, so a file it cannot list is
        never sent."""
        return dict(machine.inventory(machine.read(data)), at=datetime.datetime.now().isoformat(timespec='seconds'),
                    written=written, file=data.decode('utf-8-sig'), sha256=hashlib.sha256(data).hexdigest())

    def _seen_keep(self, v):
        """Keep v as what the Quest holds, for _machine_seen. The Quest is what counts: a failed write here is let go.
        Returns v as the page gets it (_shown)."""
        path = os.path.join(self.ws.root, MACHINE_BACKUPS, MACHINE_SEEN)
        try:
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path + '.tmp', 'w', encoding='utf-8', newline='\n') as f:
                json.dump(v, f, ensure_ascii=False, indent=1)
                f.write('\n')
            for wait in (0.05, 0.1, 0.2, 0.4, 0.8, None):
                try:
                    os.replace(path + '.tmp', path)
                    break
                except PermissionError:     # Windows: another request is reading the record just now
                    if wait is None:
                        raise
                    time.sleep(wait)
        except OSError:
            pass
        return self._shown(v)

    @staticmethod
    def _shown(v):
        """What the page gets of a _seen_of: the list, without the file."""
        return {k: x for k, x in v.items() if k not in ('file', 'sha256')}

    def _machine_seen(self, whole=False):
        """What the Quest's ball machine file held when the app last read or wrote it (_seen_of), or None (also for a
        record from before the app kept the file: the player reads the Quest again). As the page gets it (_shown)
        unless whole."""
        path = os.path.join(self.ws.root, MACHINE_BACKUPS, MACHINE_SEEN)
        try:
            with open(path, encoding='utf-8') as f:
                v = json.load(f)
        except (OSError, ValueError):
            return None
        if not (isinstance(v, dict) and isinstance(v.get('plan'), list) and isinstance(v.get('file'), str)):
            return None
        return v if whole else self._shown(v)

    def machine_view(self):
        """Every plan item with ball machine settings (needs: still to work on, picked unless the page says otherwise),
        when the newest copy kept was made (Put back), and what the game's ball machine holds (game: _machine_seen)."""
        try:
            plan, rows = self._plan_rows()
        except ValueError:          # a build from before 2.1: nothing of the plan to pick until it is rebuilt
            plan, rows = [], []
        d, kept = self._machine_kept()
        at = ''
        if kept:
            m = re.search(r'(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)', kept[-1])
            at = f'{m[1]}-{m[2]}-{m[3]}T{m[4]}:{m[5]}'
        return {'items': [{'key': r['key'], 'title': r.get('title', ''), 'title_zh': r.get('title_zh', ''), 'presets': len(ms),
                           'needs': need} for r, ms, need in machine.choices(plan, rows)],
                'quest': bool(self.ws.config().get('quest')), 'undo': at, 'game': self._machine_seen()}

    def machine_read(self):
        """Read the Quest's ball machine file (reads only) and say what it holds: machine_view with game just read."""
        host = self._machine_host()
        if not self.machine_lock.acquire(blocking=False):
            raise ValueError('the ball machine file is being written already')
        try:
            data = fetch.machine_get(host)
            if data is None:
                raise ValueError('There is no ball machine file on the Quest yet. In Eleven, open the ball machine, save '
                                 'any preset once, then try again.')
            self._seen_keep(self._seen_of(data, False))
        finally:
            self.machine_lock.release()
        return self.machine_view()

    def machine_put(self, picks=None):
        """picks: the plan item keys to put on the ball machine; None is every item still to work on."""
        host = self._machine_host()
        plan, rows = self._plan_rows()
        machine.plan_items(plan, rows, picks)       # a bad pick is told before the Quest is asked
        if not self.machine_lock.acquire(blocking=False):
            raise ValueError('the ball machine file is being written already')
        try:
            before = fetch.machine_get(host)
            if before is None:
                raise ValueError('There is no ball machine file on the Quest yet. In Eleven, open the ball machine, save '
                                 'any preset once, then try again.')
            text, info = machine.merge(before, plan, rows, picks)
            return self._machine_write(host, before, text.encode('utf-8'), info)
        finally:
            self.machine_lock.release()

    def _machine_write(self, host, before, data, info):
        """Send data in place of before (the file as read a moment ago, under machine_lock), after keeping a copy of
        before for Put back. Nothing is sent when nothing changed, or when the file changed again meanwhile."""
        if data == before:
            return dict(info, same=True, backup='', game=self._seen_keep(self._seen_of(before, False)))
        seen = self._seen_of(data, True)            # before anything is kept or sent
        if fetch.machine_get(host) != before:
            raise ValueError('The ball machine file on the Quest changed while this ran. Close the ball machine menu '
                             'in Eleven and try again.')
        d, _ = self._machine_kept()
        os.makedirs(d, exist_ok=True)
        at = datetime.datetime.now()
        while True:                                 # one copy a second at most: never over an earlier one
            kept = os.path.join(d, at.strftime('BallLauncherSettings-%Y%m%d-%H%M%S.json'))
            if not os.path.exists(kept):
                break
            at += datetime.timedelta(seconds=1)
        with open(kept, 'wb') as f:
            f.write(before)
        fetch.machine_put(host, data)
        return dict(info, same=False, backup=kept, game=self._seen_keep(seen))

    def machine_edit(self, steps, base=None, result=None):
        """The player's own changes to the ball machine file (machine.edit, with the training plan for a plan step),
        made on the file as the app last read or wrote it. Without base, what it would hold (game), the changes in words,
        the file they were made on (base: its sha256) and the file they make (result: its sha256), and nothing is sent.
        With base and result, the same sent to the Quest (a copy kept first), provided it is still exactly what was
        shown: the same file on the Quest and in the app, and the same file made from it (a rebuild may change the plan
        meanwhile). Else Stale: the page reads the Quest again and shows the changes on what it holds then."""
        seen = self._machine_seen(whole=True)
        if not seen:
            raise ValueError('Read the Quest first: the app has no copy of its ball machine file to change yet.')
        plan = self._plan_rows() if any(isinstance(st, dict) and st.get('do') == 'plan' for st in steps) else None
        if base is None:
            text, changes = machine.edit(seen['file'], steps, plan=plan)
            data = text.encode('utf-8')
            return {'game': self._shown(dict(self._seen_of(data, seen.get('written')), at=seen.get('at'))),
                    'changes': changes, 'base': seen['sha256'], 'result': hashlib.sha256(data).hexdigest()}
        host = self._machine_host()
        if not self.machine_lock.acquire(blocking=False):
            raise ValueError('the ball machine file is being written already')
        try:
            before = fetch.machine_get(host)
            if before is None or base != seen.get('sha256') or hashlib.sha256(before).hexdigest() != base:
                raise Stale('The ball machine file on the Quest changed since it was read (Eleven saves it too). Your '
                            'changes are shown again on what it holds now: look them over, then write.')
            text, changes = machine.edit(before, steps, plan=plan)
            if hashlib.sha256(text.encode('utf-8')).hexdigest() != result:
                raise Stale('What your changes make is not what was shown: the training plan changed (the dashboard was '
                            'updated) or a new day began, which the plan\'s presets carry. They are shown again: look them '
                            'over, then write.')
            return self._machine_write(host, before, text.encode('utf-8'), {'changes': changes})
        finally:
            self.machine_lock.release()

    def machine_undo(self):
        host = self._machine_host()
        d, kept = self._machine_kept()
        if not kept:
            raise ValueError('there is no copy of an earlier ball machine file to put back')
        src = os.path.join(d, kept[-1])
        with open(src, 'rb') as f:
            data = f.read()
        machine.read(data)
        if not self.machine_lock.acquire(blocking=False):
            raise ValueError('the ball machine file is being written already')
        try:
            now = fetch.machine_get(host)
            used = os.path.join(d, MACHINE_USED)
            os.makedirs(used, exist_ok=True)
            if now is not None:            # what Undo replaces is kept too, out of Undo's way
                with open(os.path.join(used, 'replaced-by-' + kept[-1]), 'wb') as f:
                    f.write(now)
            seen = self._seen_of(data, now != data)
            if now != data:
                fetch.machine_put(host, data)
            os.replace(src, os.path.join(used, kept[-1]))
            self._seen_keep(seen)
        finally:
            self.machine_lock.release()
        return dict(self.machine_view(), put_back=kept[-1])

    def receive_backup(self, stream, length):
        """A backup picked on the welcome screen: kept until the restore job unpacks it. Only into an empty workspace."""
        why = ('this folder already holds game logs; a backup is restored into an empty one' if cli.log_count(self.ws)
               else 'empty or too large' if length <= 0 or length > MAX_BACKUP else 'an import is running' if self.job.busy else '')
        if why:
            left = min(max(length, 0), 256 << 20)       # read what was sent, so the browser gets the answer and not a dropped line
            while left:
                chunk = stream.read(min(left, 1 << 20))
                if not chunk:
                    break
                left -= len(chunk)
            raise ValueError(why)
        dest = os.path.join(self.ws.root, RESTORE)
        left = length
        with open(dest + '.part', 'wb') as out:
            while left:
                chunk = stream.read(min(left, 1 << 20))
                if not chunk:
                    break
                out.write(chunk)
                left -= len(chunk)
        if left:
            os.remove(dest + '.part')
            raise ValueError('upload cut short')
        os.replace(dest + '.part', dest)

    def _restore(self, say):
        src = os.path.join(self.ws.root, RESTORE)
        try:
            got = backup.restore(src, self.ws.root, say, pack=False)       # built first; pack_soon compresses them
        finally:
            if os.path.exists(src):
                os.remove(src)
        self.ws.set(last_import=datetime.datetime.now().isoformat(timespec='seconds'))
        self._rebuild(say)
        return {'changed': True, 'new': got['logs']}

    def built(self):
        return os.path.isfile(self.site_file())

    def outdated(self):
        """Whether another version made the page: it still looks and counts as that version did, and an import that finds
        no new log would leave it so."""
        return self.built() and self.page_version() != __version__ and cli.log_count(self.ws) > 0

    def page_version(self):
        """The version that built the data in the page, as the page says; '' with no page, or one made before 3.0."""
        try:
            with open(self.site_file(), encoding='utf-8', errors='replace') as f:
                m = re.search(r'<meta name="generator" content="elevendash ([^"]+)">', f.read(4096))
        except OSError:
            return ''
        return m.group(1) if m else ''

    def match_count(self):
        """How many matches the built data holds (0 before the first build, or when the logs hold no finished match)."""
        try:
            with open(os.path.join(self.ws.build, 'matches.json'), encoding='utf-8') as f:
                return len(json.load(f).get('rows') or [])
        except (OSError, ValueError, AttributeError):
            return 0

    def site_file(self):
        return os.path.join(self.ws.site, 'index.html')

    def headline(self):
        """The first lines of the session report: which session, and the matches, games and points won."""
        try:
            lines = list(report.session_report(self.ws.build))
        except Exception:
            return []
        out = []
        for line in lines:
            if line.startswith('SESSION') or (out and line.strip().startswith(('Matches won', 'Games won', 'Points won'))):
                out.append(' '.join(line.split()))
            elif out and len(out) >= 4:
                break
        return out

    # ---- state ------------------------------------------------------------------------------------------------
    def status(self, remote=False):
        c = self.ws.config()
        v = self.job.view()
        # counted anew only between jobs: a look at every log waits its turn behind a build each time, and the page asks
        # all through one, for its percentage
        if not v['busy'] or self.held is None:
            self.held = {'logs': cli.log_count(self.ws), 'built': self.built(), 'matches': self.match_count()}
        v.update({'quest': c.get('quest', ''), 'last_import': c.get('last_import', ''), **self.held,
                  'settings': {k: c.get(k, SETTINGS[k][0]) for k in SETTINGS},
                  'version': __version__, 'page': self.page_version(), 'remote': remote, 'phone': bool(self.phone_server), 'report': self.report,
                  'trainer': self.trainer.on, 'packing': self.packing, 'speech': speech.view(c, remote),
                  'ai': model.view(c, remote), 'ask': self.ask_view(result=False)})
        if not remote:            # where things are on the computer is the computer's business
            v.update({'home': self.ws.root, 'shortcut': os.name == 'nt'})
            return v

        v['lines'] = [self.hide(x) for x in v['lines']]
        if v['result']:
            v['result'] = {k: self.hide(x) for k, x in v['result'].items()}
        return v

    def hide(self, x):
        """Text for the phone: where things are on the computer is the computer's business (the workspace, the user's
        home folder), however a message spells the path: as typed, with doubled backslashes, or with slashes."""
        if not isinstance(x, str):
            return x
        for root in sorted({self.ws.root, os.path.expanduser('~')}, key=len, reverse=True):
            for form in (root, root.replace('\\', '\\\\'), root.replace('\\', '/')):
                if form:
                    x = re.sub(re.escape(form), '…', x, flags=re.I)
        return x

    def save_settings(self, body):
        new = {}
        if 'quest' in body:
            q = str(body['quest'] or '').strip()
            new['quest'] = fetch.normalize_host(q) if q else ''
        for k, choices in SETTINGS.items():
            if k in body:
                if body[k] not in choices:
                    raise ValueError(f'{k} must be one of {", ".join(choices)}')
                new[k] = body[k]
        before = self.ws.config()
        picks = self._patches(body['patches']) if 'patches' in body else None
        new.update(speech.clean(body, before))
        new.update(model.clean(body, before))
        self.ws.set(**new)
        if 'trainer_every' in new:
            self.trainer.wake.set()        # its next wait is the new one
        job = None
        if self.built() and 'hand' in new and new['hand'] != before.get('hand', 'auto'):
            job = 'rebuild'
        elif picks:
            if not self.start_job('patches', picks=picks):          # another job began since _patches looked
                raise ValueError(BUILDING)
            return 'patches'
        elif self.built() and any(k in new and new[k] != before.get(k, SETTINGS[k][0]) for k in ('theme', 'lang')):
            job = 'site'
        if job:
            self.start_job(job)
        return job

    def _pick(self, picks, say):
        """Save the patches picked and work their levels out again. If that fails, the settings and the match data go back
        to the pick from before, which is the one the page still shows."""
        before = self.ws.config().get('patches')
        before = before if isinstance(before, dict) else {}
        step = progress.steps(self.job.reached)
        self.ws.set(patches={**before, **picks})
        try:
            cli.do_build(self.ws, say=say, picks_only=True, step=step)
            cli.do_site(self.ws, say=say, step=step)
        except BaseException:
            self.ws.set(patches=before)
            cli.do_build(self.ws, say=say, picks_only=True)
            raise

    def _patches(self, picks):
        """The patches picked for some levels, {'100': ['0.477.40']}, as the settings keep them (patches.keep)."""
        if self.job.busy:
            raise ValueError(BUILDING)
        there = {}
        for r in facts._rows(self.ws.build, 'patches'):
            there.setdefault(str(r['level']), []).append(r['patch'])
        if not isinstance(picks, dict) or not picks or any(lv not in there for lv in picks):
            raise ValueError('no such level in your matches')
        return {lv: patches.keep(on, there[lv]) for lv, on in picks.items()}

    def _notes(self):
        try:
            with open(os.path.join(self.ws.root, NOTES), encoding='utf-8') as f:
                v = json.load(f)
        except FileNotFoundError:
            return {}
        if not isinstance(v, dict):
            raise ValueError(f'{NOTES} does not hold notes')
        return v

    def read_notes(self):
        try:
            with self.notes_lock:
                return self._notes()
        except ValueError:
            return {}

    def change_notes(self, changed):
        """Keep the notes a page sends, and remove the ones it sends without a text. The others stay: another page, such
        as the one on the phone, may have written them since. A file that cannot be read is never written over."""
        if not isinstance(changed, dict):
            raise ValueError('notes must be an object')
        path = os.path.join(self.ws.root, NOTES)
        with self.notes_lock:
            notes = self._notes()
            for k, v in changed.items():
                text = v.get('text') if isinstance(v, dict) else None
                if isinstance(text, str) and text.strip():
                    notes[k[:200]] = {'text': text[:2000], 'at': str(v.get('at', ''))[:40]}
                else:
                    notes.pop(k[:200], None)
            with open(path + '.tmp', 'w', encoding='utf-8', newline='\n') as f:
                json.dump(notes, f, ensure_ascii=False, indent=1)
                f.write('\n')
            os.replace(path + '.tmp', path)

    def receive_log(self, name, stream, length):
        if not fetch.LOG_NAME.match(name or ''):
            raise ValueError(f'not a game log name: {name!r} (game logs are named like ALL-11.17.2026.3.31.58.PM.log)')
        if length <= 0 or length > MAX_LOG:
            raise ValueError('empty or too large')
        inbox = os.path.join(self.ws.root, INCOMING)
        os.makedirs(inbox, exist_ok=True)
        dest = os.path.join(inbox, name)
        left = length
        with open(dest + '.part', 'wb') as out:
            while left:
                chunk = stream.read(min(left, 1 << 20))
                if not chunk:
                    break
                out.write(chunk)
                left -= len(chunk)
        if left:
            os.remove(dest + '.part')
            raise ValueError('upload cut short')
        os.replace(dest + '.part', dest)

    # ---- pages ------------------------------------------------------------------------------------------------
    def page(self):
        """The dashboard with the app bar on top, or the welcome page while there is no data yet."""
        if not self.built() or not self.match_count():
            return welcome_page(self.token, self.ws.config())
        path = self.site_file()
        mtime = os.path.getmtime(path)
        if self.page_cache[0] != mtime:
            with open(path, encoding='utf-8') as f:
                self.page_cache = (mtime, f.read())
        return inject(self.page_cache[1], self.token)

    # ---- running ----------------------------------------------------------------------------------------------
    def url(self):
        return f'http://127.0.0.1:{self.port}/'

    def bind(self):
        handler = type('Handler', (Handler,), {'app': self})
        # Started again right after Stop, the old app can hold the usual port for a moment as it closes: wait a
        # second for it before taking any free port, which would give the dashboard a new address.
        for i in range(5):
            try:
                self.server = Server(('127.0.0.1', self.port), handler)
                break
            except OSError:
                if not self.port or i == 4:
                    self.server = Server(('127.0.0.1', 0), handler)        # the usual port is taken: any free one
                    break
                time.sleep(0.25)
        self.port = self.server.server_address[1]
        return self

    def serve(self):
        if self.server is None:
            self.bind()
        state = os.path.join(self.ws.root, STATE)
        with open(state, 'w', encoding='utf-8') as f:
            json.dump({'port': self.port, 'pid': os.getpid()}, f)
        threading.Thread(target=self._watch_idle, daemon=True).start()
        if self.outdated():
            self.start_job('update')
        else:
            self.pack_soon()            # logs an earlier run left plain (closed while packing), or kept as .gz by 1.2
        self.start_phone()
        if self.open_browser:
            threading.Timer(0.3, lambda: webbrowser.open(self.url())).start()
        try:
            self.server.serve_forever(poll_interval=0.5)
        finally:
            self.stopping = True
            self.pack_stop.set()        # packing stops within a chunk, leaving the log it was on as it was
            if self.pack_lock.acquire(timeout=5):
                self.pack_lock.release()
            self.stop_phone()
            self.server.server_close()
            try:
                with open(state, encoding='utf-8') as f:
                    mine = json.load(f).get('pid') == os.getpid()
                if mine:                    # closed first: Windows cannot delete an open file
                    os.remove(state)
            except (OSError, ValueError):
                pass

    def _watch_idle(self):
        while True:
            time.sleep(15)
            # with the phone link on, the app stays up: the phone may ask at any time
            if (self.idle_exit and not self.job.busy and not self.packing and not self.phone_server and not self.asking['busy']
                    and time.monotonic() - self.seen > self.idle_exit):
                threading.Thread(target=self.server.shutdown, daemon=True).start()
                return

    # ---- the phone, over Tailscale ------------------------------------------------------------------------------
    # With the phone link on, a second server listens on this computer's Tailscale address only, so only devices
    # signed in to the same tailnet reach it, over Tailscale's encrypted connection. Each request must also carry
    # the phone key: in the link (?k=, which the QR code holds) or in the cookie the first visit leaves.
    def phone_key(self):
        c = self.ws.config()
        if not c.get('phone_key'):
            self.ws.set(phone_key=secrets.token_urlsafe(16))
            c = self.ws.config()
        return c['phone_key']

    def phone_url(self):
        if not self.phone_server:
            return ''
        # The address, not the MagicDNS name: ts.net is on browsers' HSTS preload list, so they turn http://….ts.net
        # into https://, which this plain server does not speak. Tailscale already encrypts the connection.
        return f'http://{self.phone_where["ip"]}:{self.phone_port}/?k={self.phone_key()}'

    def phone_hosts(self):
        w = self.phone_where or {}
        return {f'{h}:{self.phone_port}'.lower() for h in (w.get('ip'), w.get('name')) if h}

    def start_phone(self):
        """Listen on the Tailscale address when the phone link is on. Tailscale may come up after this app (at login,
        say), so it keeps trying every half minute until it can."""
        with self.phone_lock:
            if self.phone_server or not self.ws.config().get('phone') or self.phone_trying:
                return
            self.phone_trying = True
        threading.Thread(target=self._phone_loop, daemon=True, name='elevendash-phone').start()

    def _phone_loop(self):
        try:
            while self.ws.config().get('phone') and not self.phone_server and not self.stopping:
                where = tailscale()
                if where:
                    try:
                        self._bind_phone(where)
                        return
                    except OSError as e:
                        self.phone_error = f'could not listen on {where["ip"]}: {e}'
                else:
                    self.phone_error = 'Tailscale is not running on this computer'
                for _ in range(30):
                    if self.stopping or not self.ws.config().get('phone'):
                        return
                    time.sleep(1)
        finally:
            self.phone_trying = False

    def _bind_phone(self, where):
        handler = type('PhoneHandler', (Handler,), {'app': self, 'remote': True})
        want = int(self.ws.config().get('phone_port') or PORT)
        try:
            srv = Server((where['ip'], want), handler)
        except OSError:
            srv = Server((where['ip'], 0), handler)
        self.phone_where, self.phone_port, self.phone_error = where, srv.server_address[1], ''
        self.phone_key()
        if self.ws.config().get('phone_port') != self.phone_port:
            self.ws.set(phone_port=self.phone_port)
        self.phone_server = srv
        threading.Thread(target=srv.serve_forever, kwargs={'poll_interval': 0.5}, daemon=True).start()

    def stop_phone(self):
        srv, self.phone_server = self.phone_server, None
        if srv:
            srv.shutdown()
            srv.server_close()

    def set_phone(self, body):
        """Turn the phone link on or off, make a new key (the old link stops working), start with Windows or not."""
        if 'on' in body:
            self.ws.set(phone=bool(body['on']))
            if body['on']:
                self.start_phone()
                for _ in range(40):                 # give it a moment, so the answer can carry the link
                    if self.phone_server or self.phone_error:
                        break
                    time.sleep(0.1)
            else:
                self.stop_phone()
        if body.get('new_key'):
            self.ws.set(phone_key=secrets.token_urlsafe(16))
        if 'startup' in body:
            set_startup(self.ws.root, bool(body['startup']))
        return self.phone_view()

    def phone_view(self):
        url = self.phone_url()
        return {'on': bool(self.ws.config().get('phone')), 'url': url, 'qr': qr.svg(url) if url else '',
                'listening': bool(self.phone_server), 'error': '' if self.phone_server else self.phone_error,
                'startup': startup_exists(), 'startup_possible': os.name == 'nt'}


def tailscale():
    """This computer's Tailscale address and name ({'ip', 'name'}), or None when Tailscale is not up."""
    exe = shutil.which('tailscale')
    if not exe:
        for p in (r'C:\Program Files\Tailscale\tailscale.exe', '/Applications/Tailscale.app/Contents/MacOS/Tailscale'):
            if os.path.isfile(p):
                exe = p
                break
    flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    if exe:
        try:
            r = subprocess.run([exe, 'status', '--json'], capture_output=True, text=True, timeout=10, creationflags=flags)
            me = json.loads(r.stdout).get('Self') or {}
            ips = [ip for ip in me.get('TailscaleIPs') or [] if is_tailscale_ip(ip)]
            if ips and me.get('Online', True):
                return {'ip': ips[0], 'name': (me.get('DNSName') or '').rstrip('.').lower()}
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
    try:       # no command line to ask: an address of this computer in Tailscale's range
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            if is_tailscale_ip(info[4][0]):
                return {'ip': info[4][0], 'name': ''}
    except OSError:
        pass
    return None


def is_tailscale_ip(ip):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    return a.version == 4 and a in ipaddress.ip_network('100.64.0.0/10')


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    # Elsewhere this only lets the port be taken again while the last app's connections wind down; on Windows it would
    # let two apps listen on one port, so it stays off there.
    allow_reuse_address = os.name != 'nt'


class Handler(http.server.BaseHTTPRequestHandler):
    app = None
    remote = False              # True on the phone server (the Tailscale address)
    server_version = 'elevendash'
    sys_version = ''
    COOKIE = 'ed_phone'
    body_read = False           # the request's body has been read to its end

    def log_message(self, *args):
        pass

    def finish(self):
        """A refused request is answered before its body has come in. Closing the connection then resets it, and on
        Windows the answer is lost with it. So what is still sent is read and dropped first, for two seconds at most."""
        sent = getattr(self, 'headers', None) and self.headers.get('Content-Length')
        if sent and sent != '0' and not self.body_read:
            with contextlib.suppress(OSError):
                self.connection.shutdown(socket.SHUT_WR)
                end = time.monotonic() + 2
                while (left := end - time.monotonic()) > 0:
                    self.connection.settimeout(left)
                    if not self.connection.recv(1 << 16):
                        break
        super().finish()

    # Only this computer, and only pages this server served: the Host must be ours (no other name pointed at
    # 127.0.0.1), and every /api call must carry the page's key, which no other website can read. On the phone
    # server: the Host must be this computer's Tailscale address or name, and every request must carry the phone key.
    def _hosts(self):
        if self.remote:
            return self.app.phone_hosts()
        return {f'127.0.0.1:{self.app.port}', f'localhost:{self.app.port}'}

    def _host_ok(self):
        return (self.headers.get('Host') or '').lower() in self._hosts()

    def _query_key(self):
        return urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('k', [''])[0]

    def _cookie_key(self):
        for part in (self.headers.get('Cookie') or '').split(';'):
            name, _, value = part.strip().partition('=')
            if name == self.COOKIE:
                return value
        return ''

    def _phone_ok(self):
        key = self.app.phone_key()
        return any(k and _same(k, key) for k in (self._query_key(), self._cookie_key()))

    def _api_ok(self):
        if not _same(self.headers.get('X-Elevendash', ''), self.app.token):
            return False
        origin = self.headers.get('Origin')
        return origin is None or origin.lower() in {'http://' + h for h in self._hosts()}

    def _send(self, code, body, ctype='application/json; charset=utf-8', cookie=None):
        data = body if isinstance(body, bytes) else (json.dumps(body, ensure_ascii=False) if not isinstance(body, str) else body).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', ctype)
        if cookie:
            self.send_header('Set-Cookie', f'{self.COOKIE}={cookie}; Path=/; Max-Age=31536000; HttpOnly; SameSite=Strict')
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.send_header('X-Content-Type-Options', 'nosniff')
        self.send_header('Referrer-Policy', 'no-referrer')
        self.send_header('X-Frame-Options', 'DENY')                      # no other page may frame the app's buttons
        self.send_header('Content-Security-Policy', "frame-ancestors 'none'")
        self.end_headers()
        if self.command != 'HEAD':
            self.wfile.write(data)

    def _length(self):
        """The request body's length; a negative or unreadable one is refused (it would leave the thread waiting)."""
        try:
            n = int(self.headers.get('Content-Length') or 0)
        except ValueError:
            n = -1
        if n < 0:
            raise ValueError('bad length')
        return n

    def _body(self, limit):
        n = self._length()
        if n > limit:
            raise ValueError('too large')
        raw = self.rfile.read(n) if n else b''
        self.body_read = True
        if len(raw) < n:
            raise ValueError('cut short')
        return json.loads(raw.decode('utf-8')) if raw else {}

    def _route(self):
        if not self._host_ok():
            return self._send(403, {'error': 'host'})
        path = urllib.parse.urlsplit(self.path).path
        if self.remote and not self._phone_ok():
            if path.startswith('/api/'):
                return self._send(403, {'error': 'phone key'})
            return self._send(403, OLD_LINK, 'text/html; charset=utf-8')
        if path == '/api/hello' and not self.remote:      # no key: lets a second start find this one, and a restarted page its new app
            return self._send(200, {'app': 'elevendash', 'root': self.app.ws.root, 'pid': os.getpid()})
        if path.startswith('/api/'):
            if not self._api_ok():
                return self._send(403, {'error': 'key'})
            self.app.seen = time.monotonic()
            return self._api(path)
        if self.command in ('GET', 'HEAD') and path in ('/', '/index.html'):
            self.app.seen = time.monotonic()
            cookie = self.app.phone_key() if self.remote and self._query_key() else None
            return self._send(200, self.app.page(), 'text/html; charset=utf-8', cookie=cookie)
        if path == '/favicon.ico':
            return self._send(204, b'')
        return self._send(404, {'error': 'not found'})

    def _api(self, path):
        app, m = self.app, self.command
        try:
            if path == '/api/status' and m == 'GET':
                return self._send(200, app.status(self.remote))
            if path == '/api/import' and m == 'POST':
                kind = self._body(4096).get('source', 'quest')
                if kind not in ('quest', 'files', 'rebuild'):
                    raise ValueError('source must be quest, files or rebuild')
                started = app.start_job(kind)
                return self._send(202 if started else 409, app.status(self.remote))
            if path == '/api/upload' and m == 'POST':
                name = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('name', [''])[0]
                app.receive_log(name, self.rfile, self._length())
                self.body_read = True
                return self._send(200, {'ok': True})
            if path == '/api/settings' and m == 'POST':
                body = self._body(4096)
                if self.remote and any(k in body for k in ('quest', 'speech_forget', *speech.FIELDS, 'ai_forget', *model.FIELDS)):      # the phone never points the computer at another address
                    return self._send(403, {'error': 'only on the computer itself'})
                job = app.save_settings(body)
                return self._send(200, dict(app.status(self.remote), started=job))
            if path == '/api/check' and m == 'POST' and self.remote:
                return self._send(403, {'error': 'only on the computer itself'})
            if path == '/api/check' and m == 'POST':
                return self._send(200, fetch.check(self._body(4096).get('quest', '')))
            if path == '/api/notes' and m == 'GET':
                return self._send(200, app.read_notes())
            if path == '/api/notes' and m == 'PATCH':
                app.change_notes(self._body(MAX_NOTES))
                return self._send(200, {'ok': True})
            if path in ('/api/shortcut', '/api/folder', '/api/phone', '/api/quit', '/api/restart', '/api/backup', '/api/restore', '/api/export', '/api/diagnose',
                        '/api/share', '/api/machine', '/api/logs', '/api/books', '/api/books/add', '/api/ai/try') and self.remote:
                return self._send(403, {'error': 'only on the computer itself'})
            if path == '/api/quit' and m == 'POST':
                if app.job.busy:
                    raise ValueError('an import is running; stop when it is done')
                self._send(200, {'ok': True})
                threading.Thread(target=app.server.shutdown, daemon=True).start()
                return None
            if path == '/api/restart' and m == 'POST':     # stop, then run() starts a new app on the same port
                if app.job.busy:
                    raise ValueError('an import is running; restart when it is done')
                app.restart = True
                self._send(200, {'ok': True, 'pid': os.getpid()})
                threading.Thread(target=app.server.shutdown, daemon=True).start()
                return None
            if path == '/api/speak' and m == 'POST':       # a tip read out by the speech server set in Settings › Trainer
                body = self._body(8192)
                try:
                    sound, ctype = speech.speak(app.ws.config(), body.get('text'), 'zh' if body.get('lang') == 'zh' else 'en')
                except speech.SpeechError as e:
                    why = str(e)
                    if self.remote:                         # the phone is not told the server's address
                        why = re.sub(r'^The speech server at \S+', 'The speech server', why, count=1)
                    return self._send(502, {'error': why})
                return self._send(200, sound, ctype)
            if path == '/api/shortcut' and m == 'POST':
                return self._send(200, {'made': make_shortcuts(app.ws.root)})
            if path == '/api/folder' and m == 'POST':
                sub = self._body(4096).get('sub', '')
                where = os.path.join(app.ws.root, sub) if sub in FOLDERS else app.ws.root
                open_folder(where if os.path.isdir(where) else app.ws.root)
                return self._send(200, {'ok': True})
            if path == '/api/backup' and m == 'POST':
                return self._send(200, app.make_backup())
            if path == '/api/diagnose' and m == 'POST':
                return self._send(200, app.make_diagnose())
            if path == '/api/export' and m == 'POST':
                body = self._body(4096)
                return self._send(200, app.make_export(body.get('format', 'csv'), body.get('lang')))
            if path == '/api/logs' and m == 'GET':
                return self._send(200, app.logs_view())
            if path == '/api/logs' and m == 'POST':      # a zip of the logs, redacted as picked (a job: it takes a while)
                started = app.export_logs(self._body(1 << 20))
                return self._send(202 if started else 409, app.status(self.remote))
            if path == '/api/coach' and m == 'GET':     # one length in both languages, and every length's size; writes nothing
                length = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('length', [None])[0]
                return self._send(200, app.coach_view(length, remote=self.remote))
            if path == '/api/coach' and m == 'POST':    # keep it, with the facts it gives
                body = self._body(4096)
                return self._send(200, app.coach_brief(keep=True, remote=self.remote, length=body.get('length')))
            if path == '/api/plan' and m == 'GET':      # the plans kept and still used
                return self._send(200, app.plans_view())
            if path == '/api/plan' and m == 'POST':     # an AI's answer pasted back: checked, and kept if it passes
                return self._send(200, app.check_plan(self._body(1 << 20)))
            if path == '/api/plan/withdraw' and m == 'POST':
                return self._send(200, app.withdraw_plan(self._body(4096).get('id')))
            if path == '/api/ask' and m == 'POST':      # Ask my AI: the brief sent to the AI connected, in the background
                started = app.ask_start(self._body(4096).get('length'))
                return self._send(202 if started else 409, app.ask_view(remote=self.remote))
            if path == '/api/ask' and m == 'GET':       # where it is, and the last one's answer checked
                return self._send(200, app.ask_view(remote=self.remote))
            if path == '/api/ask/stop' and m == 'POST':
                app.ask_stop()
                return self._send(200, app.ask_view(remote=self.remote))
            if path == '/api/ai/try' and m == 'POST':   # Save and try, in Connect your AI
                return self._send(200, app.ai_try())
            if path == '/api/live' and m == 'GET':
                try:
                    since = int(urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('since', ['0'])[0])
                except ValueError:
                    since = 0
                return self._send(200, app.trainer.view(since))
            if path == '/api/live' and m == 'POST':
                on = self._body(4096).get('on')
                if not isinstance(on, bool):
                    raise ValueError('on must be true or false')
                if on and not app.ws.config().get('quest'):
                    raise ValueError("No Quest address yet: enter it in Settings first.")
                return self._send(200, app.trainer.set(on))
            if path == '/api/machine' and m == 'GET':
                return self._send(200, app.machine_view())
            if path == '/api/machine' and m == 'POST':
                body = self._body(1 << 16)
                action, picks = body.get('action'), body.get('items')
                if action not in ('put', 'undo', 'read', 'edit'):
                    raise ValueError('action must be put, undo, read or edit')
                if action == 'edit':
                    steps, base, result = body.get('changes'), body.get('base'), body.get('result')
                    sha = lambda v: isinstance(v, str) and len(v) == 64
                    if not isinstance(steps, list) or len(steps) > 500 or not (base is None and result is None or sha(base) and sha(result)):
                        raise ValueError('changes must be a list of at most 500; to write them, base and result are the sha256 '
                                         'of the file they were shown on and of the file they make')
                    try:
                        return self._send(200, app.machine_edit(steps, base, result))
                    except Stale as e:              # not 409, which the page takes for another job running
                        return self._send(412, {'error': str(e)})
                    except fetch.QuestUnreachable:
                        return self._send(502, {'error': 'unreachable'})
                if picks is not None and (not isinstance(picks, list) or len(picks) > 50
                                          or not all(isinstance(k, str) and len(k) <= 40 for k in picks)):
                    raise ValueError('items must be a list of plan item keys')
                try:
                    return self._send(200, app.machine_put(picks) if action == 'put' else app.machine_undo() if action == 'undo'
                                      else app.machine_read())
                except fetch.QuestUnreachable:
                    return self._send(502, {'error': 'unreachable'})
            if path == '/api/share' and m == 'POST':
                keys = self._body(1 << 20).get('matches')
                if not isinstance(keys, list) or not keys or not all(isinstance(k, str) for k in keys):
                    raise ValueError('pick some matches first')
                if not app.built():
                    raise ValueError('there is no match data to share yet')
                started = app.start_job('share', keys=keys)
                return self._send(202 if started else 409, app.status(self.remote))
            if path == '/api/restore' and m == 'POST':
                app.receive_backup(self.rfile, self._length())
                started = app.start_job('restore')
                return self._send(202 if started else 409, app.status(self.remote))
            if path == '/api/books' and m == 'GET':
                return self._send(200, app.books_view())
            if path == '/api/books' and m == 'POST':
                return self._send(200, app.books_action(self._body(4096)))
            if path == '/api/books/add' and m == 'POST':     # the book's bytes; its file name in ?name=
                name = urllib.parse.parse_qs(urllib.parse.urlsplit(self.path).query).get('name', [''])[0]
                where = app.receive_book(name, self.rfile, self._length())
                started = app.start_job('book', path=where, name=name)
                if not started:
                    os.remove(where)
                return self._send(202 if started else 409, app.status(self.remote))
            if path == '/api/phone' and m == 'GET':
                return self._send(200, app.phone_view())
            if path == '/api/phone' and m == 'POST':
                return self._send(200, app.set_phone(self._body(4096)))
            return self._send(404, {'error': 'not found'})
        except (ValueError, OSError, RuntimeError, UnicodeError) as e:
            return self._send(400, {'error': app.hide(str(e)) if self.remote else str(e)})

    def do_GET(self):
        self._route()

    def do_HEAD(self):
        self._route()

    def do_POST(self):
        self._route()

    def do_PATCH(self):
        self._route()


OLD_LINK = ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,'
            'initial-scale=1"><title>Eleven Dashboard</title></head><body style="font:16px/1.5 system-ui,sans-serif;'
            'background:#0b1018;color:#eef1f5;padding:24px;max-width:36em">'
            '<h1 style="font-size:22px">This link needs a new key</h1><p>Open Eleven Dashboard on your computer, then '
            '<b>Settings › Open on my phone</b>, and scan the code there again.</p>'
            '<p lang="zh-Hant">請在電腦上開啟 Eleven 儀表板，前往<b>設定 › 在手機上開啟</b>，再掃描一次那裡的條碼。</p></body></html>')


# ---- the bar above the dashboard ------------------------------------------------------------------------------
_HERE = os.path.dirname(os.path.abspath(__file__))


def _web(name):
    with open(os.path.join(_HERE, 'web', name), encoding='utf-8') as f:
        return f.read()


def app_parts(token):
    """The bar's style, markup and script. The first script runs before the page's own, so the page finds
    window.__elevendashApp (its notes go to the workspace through it)."""
    conf = json.dumps({'token': token, 'zh': CHINESE}).replace('<', '\\u003c')
    head = (f'<style>{_web("app.css")}</style>'
            f'<script>window.__elevendashApp={{conf:{conf}}};\n{_web("app-head.js")}</script>')
    return head, _web('app.html'), f'<script>{_web("app.js")}</script>'


def inject(html, token):
    head, bar, script = app_parts(token)
    html = html.replace('</head>', head + '</head>', 1)
    html = html.replace('<div id="dash-root">', bar + '<div id="dash-root">', 1)
    return html.replace('</body>', script + '</body>', 1)


def welcome_page(token, config=None):
    head, bar, script = app_parts(token)
    look = read_look()
    c = config or {}
    theme = c.get('theme') if c.get('theme') in ('dark', 'light') else 'dark'
    # the language saved in Settings, or until one is saved, the browser's; English while Chinese is not shown
    if not CHINESE:
        lang = 'document.documentElement.lang="en";'
    elif c.get('lang') in ('en', 'zh'):
        lang = 'document.documentElement.lang=' + json.dumps('zh-Hant' if c['lang'] == 'zh' else 'en') + ';'
    else:
        lang = 'document.documentElement.lang=(navigator.language||"").toLowerCase().startsWith("zh")?"zh-Hant":"en";'
    return (f'<!doctype html><html lang="en" data-theme="{theme}"><head><meta charset="utf-8">'
            '<meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>{APP_NAME}</title>{ICON}<style>{tokens_css(look)}body{{margin:0;background:var(--color-bg);color:var(--color-fg);'
            'font:15px/1.5 system-ui,-apple-system,"Segoe UI",Roboto,"Microsoft JhengHei","PingFang TC",sans-serif}</style>'
            f'{head}</head><body class="ed-welcome-page">{bar}{_web("welcome.html")}'
            f'<script>{lang}</script>'
            f'{script}</body></html>')


# ---- the desktop -------------------------------------------------------------------------------------------------
def launch_command(root, extra=()):
    """What a shortcut runs: the packaged app itself, or this Python without a console window."""
    if getattr(sys, 'frozen', False):
        return sys.executable, ['--dir', root, 'app', *extra]
    exe = sys.executable
    if os.name == 'nt':
        w = os.path.join(os.path.dirname(exe), 'pythonw.exe')
        exe = w if os.path.isfile(w) else exe
    return exe, ['-m', 'elevendash', '--dir', root, 'app', *extra]


def start_again(root, port):
    """Restart the app: a new one on the same workspace and port, without a browser tab (the open page reloads
    itself), detached from this one, which is about to end. Called once this one has let go of the port."""
    exe, args = launch_command(root, ('--no-browser', '--port', str(port)))
    kw = {'stdin': subprocess.DEVNULL, 'stdout': subprocess.DEVNULL, 'stderr': subprocess.DEVNULL, 'close_fds': True,
          'cwd': root}
    if getattr(sys, 'frozen', False):          # the packaged app: the new copy sets itself up afresh, not from this one's
        kw['env'] = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT='1')
    if os.name == 'nt':
        kw['creationflags'] = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        kw['start_new_session'] = True
    subprocess.Popen([exe, *args], **kw)


def _startup_link():
    if os.name != 'nt':
        return None
    base = os.path.join(os.environ.get('APPDATA', ''), 'Microsoft', 'Windows', 'Start Menu', 'Programs', 'Startup')
    return os.path.join(base, APP_NAME + '.lnk')


def startup_exists():
    p = _startup_link()
    return bool(p and os.path.isfile(p))


def set_startup(root, on):
    """Start the app (without a browser tab) when you sign in to Windows, so the phone link works all day."""
    p = _startup_link()
    if not p:
        raise RuntimeError('starting with the computer is set up on Windows only')
    if on:
        make_shortcuts(root, places=('Startup',), extra=('--no-browser',))
    elif os.path.isfile(p):
        os.remove(p)


def make_shortcuts(root, places=('Programs', 'Desktop'), extra=()):
    """A Start menu and a desktop shortcut named Eleven Dashboard (Windows). Returns the paths made."""
    if os.name != 'nt':
        raise RuntimeError('shortcuts are made on Windows only; elsewhere run "elevendash app"')
    exe, args = launch_command(root, extra)
    env = dict(os.environ, ED_TARGET=exe, ED_ARGS=subprocess.list2cmdline(args), ED_DIR=root, ED_NAME=APP_NAME,
               ED_PLACES=','.join(places))
    script = ("$sh=New-Object -ComObject WScript.Shell;"
              "foreach($d in @($env:ED_PLACES.Split(',') | ForEach-Object {[Environment]::GetFolderPath($_)})){"
              "$p=Join-Path $d ($env:ED_NAME+'.lnk');$s=$sh.CreateShortcut($p);$s.TargetPath=$env:ED_TARGET;"
              "$s.Arguments=$env:ED_ARGS;$s.WorkingDirectory=$env:ED_DIR;"
              "$s.Description='Your Eleven Table Tennis dashboard';$s.Save();$p}")
    r = subprocess.run(['powershell', '-NoProfile', '-NonInteractive', '-Command', script], env=env, capture_output=True,
                       text=True, timeout=60, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    if r.returncode:
        raise RuntimeError('could not make the shortcuts: ' + (r.stderr.strip().splitlines() or ['unknown error'])[-1])
    return [line.strip() for line in r.stdout.splitlines() if line.strip()]


def open_folder(path):
    try:
        if os.name == 'nt':
            os.startfile(path)
        elif sys.platform == 'darwin':
            subprocess.Popen(['open', path])
        else:
            subprocess.Popen(['xdg-open', path])
    except OSError:
        raise RuntimeError(f'This computer has no program set to open folders. Your files are in {path}') from None


def running_port(ws):
    """The port of an app already serving this workspace, or None."""
    try:
        with open(os.path.join(ws.root, STATE), encoding='utf-8') as f:
            port = int(json.load(f)['port'])
        with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/hello', timeout=2) as r:
            v = json.load(r)
        return port if v.get('app') == 'elevendash' and os.path.normcase(v.get('root', '')) == os.path.normcase(ws.root) else None
    except Exception:
        return None


def run(explicit_dir=None, port=PORT, open_browser=True, shortcut=False, say=print):
    ws = pick_workspace(explicit_dir)
    if shortcut:
        for p in make_shortcuts(ws.root):
            say(f'Shortcut: {p}')
        return 0
    other = running_port(ws)
    if other:
        if open_browser:
            webbrowser.open(f'http://127.0.0.1:{other}/')
        say(f'{APP_NAME} is already running: http://127.0.0.1:{other}/')
        return 0
    lower_priority()
    app = App(ws, port, open_browser=open_browser).bind()
    say(f'{APP_NAME}: {app.url()} (this computer only), data in {ws.root}')
    say(f'It stops by itself {IDLE_EXIT // 60} minutes after the last dashboard tab is closed, or press Ctrl+C.')
    try:
        app.serve()
    except KeyboardInterrupt:
        pass
    if app.restart:
        start_again(ws.root, app.port)
    return 0
