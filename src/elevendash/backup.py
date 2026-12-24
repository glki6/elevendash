"""One file holding a whole workspace, to move it to another computer.

A backup is a zip of what cannot be made again: the game logs, your notes, journal and goals (notes.json), the video
record (videos.json), the coaching plans your AI wrote (plans.json) and the settings. The built data and the dashboard are left out; restoring builds them again.

The logs hold your Eleven and Meta account tokens, so a backup is as private as the workspace itself: keep it on your
own drives, and never send or post it. To show someone your matches, send the dashboard file (elevendash site, or
elevendash share for some matches only).

Restoring takes only the names a backup may hold, each to its own place, so a file made to look like a backup cannot
write anywhere else. It goes into a workspace that holds no game logs yet.

The workspace keeps its logs compressed (logstore); in a backup each log is the plain ALL-….log, as the game wrote it
(the zip compresses it as much), so a backup reads the same in any version. Restoring compresses them again (the
app and `elevendash restore` after the dashboard is built: restore(pack=False), then logstore.compress_all).
"""
import datetime
import json
import os
import shutil
import time
import zipfile

from . import __version__, logstore, workspace
from .logstore import LOG_NAME

MARK = 'elevendash-backup.json'                 # says what the file is
FILES = ('notes.json', 'videos.json', 'plans.json')     # kept as they are (plans.json: the coaching plans kept)
# of elevendash.json, with the kind of value each may have; the rest belongs to one computer
SETTINGS = {**dict.fromkeys(('version', 'quest', 'hand', 'theme', 'lang', 'sample', 'videos', 'books_mode'), (str, int, bool)),
            'patches': dict}        # the patches each AI level counts (patches.py)
# Your coaching books (books/) are never in a backup: they stay on the computer they were added on.
MAX_FILE = 1 << 30                              # the largest log taken out of a backup
MAX_TOTAL = 16 << 30


def _logs(ws):
    return logstore.names(ws.logs)


def make(ws, out=None):
    """Write the backup of a workspace. Returns (path, {'logs': how many, 'bytes': its size})."""
    kept = logstore.files(ws.logs)
    names = list(kept)
    if not names:
        raise ValueError('there are no game logs to back up yet')
    now = datetime.datetime.now()
    out = os.path.abspath(out or os.path.join(ws.root, 'backups', f'elevendash-backup-{now:%Y-%m-%d-%H%M}.zip'))
    os.makedirs(os.path.dirname(out), exist_ok=True)
    part = out + '.part'
    try:
        with zipfile.ZipFile(part, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
            z.writestr(MARK, json.dumps({'app': 'elevendash', 'version': __version__, 'made': now.isoformat(timespec='seconds'),
                                         'logs': len(names)}, indent=1))
            c = ws.config()
            z.writestr(workspace.CONFIG, json.dumps({k: c[k] for k in SETTINGS if k in c}, indent=1))
            for name in FILES:
                path = os.path.join(ws.root, name)
                if os.path.isfile(path):
                    z.write(path, name)
            for name in names:
                p = kept[name]
                info = zipfile.ZipInfo('logs/' + name, time.localtime(os.path.getmtime(p))[:6])
                info.compress_type = zipfile.ZIP_DEFLATED
                with logstore.open_bytes(p) as src, z.open(info, 'w') as dst:
                    shutil.copyfileobj(src, dst, 1 << 20)
        os.replace(part, out)
    finally:
        if os.path.exists(part):
            os.remove(part)
    return out, {'logs': len(names), 'bytes': os.path.getsize(out)}


def restore(path, root, say=print, pack=True):
    """Unpack a backup into the workspace at root (made if it is not there), which must hold no game logs yet.
    pack: compress the logs now; without it they are left plain, to be compressed after the build.
    Returns {'logs': how many, 'notes': whether notes came with it}."""
    try:
        return _restore(path, root, say, pack)
    except zipfile.BadZipFile:
        raise ValueError('that backup is damaged and could not be read')


def _restore(path, root, say, pack=True):
    if not zipfile.is_zipfile(path):
        raise ValueError('that is not an elevendash backup (not a zip file)')
    with zipfile.ZipFile(path) as z:
        infos = {i.filename: i for i in z.infolist() if not i.is_dir()}
        try:
            mark = json.loads(z.read(infos[MARK]).decode('utf-8')) if infos[MARK].file_size < 65536 else {}
        except (KeyError, ValueError):
            mark = {}
        if not isinstance(mark, dict) or mark.get('app') != 'elevendash':
            raise ValueError('that is not an elevendash backup')
        logs = [n for n in infos if n.startswith('logs/') and LOG_NAME.match(n[5:])]
        if not logs:
            raise ValueError('that backup holds no game logs')
        take = logs + [n for n in FILES if n in infos]
        if any(infos[n].file_size > MAX_FILE for n in take) or sum(infos[n].file_size for n in take) > MAX_TOTAL:
            raise ValueError('that backup is larger than any workspace should be')
        ws = workspace.init(root)
        if _logs(ws):
            raise ValueError(f'{ws.root} already holds game logs. Restore into a new or empty folder, so two sets of matches never mix.')
        settings = {}
        if workspace.CONFIG in infos and infos[workspace.CONFIG].file_size < 65536:
            try:
                c = json.loads(z.read(infos[workspace.CONFIG]).decode('utf-8'))
                settings = {k: c[k] for k, kind in SETTINGS.items() if isinstance(c, dict) and isinstance(c.get(k), kind)}
            except ValueError:
                pass
        for n in take:
            dest = os.path.join(ws.logs, n[5:]) if n.startswith('logs/') else os.path.join(ws.root, n)
            with z.open(infos[n]) as src, open(dest + '.part', 'wb') as out:
                shutil.copyfileobj(src, out, 1 << 20)
            os.replace(dest + '.part', dest)
        if settings:
            ws.set(**settings)
    if pack:
        logstore.compress_all(ws.logs)
    say(f'  Restored {len(logs)} log file(s) into {ws.root}' + (f', made by elevendash {mark["version"]}' if mark.get('version') else ''))
    return {'logs': len(logs), 'notes': 'notes.json' in take}
