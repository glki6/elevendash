"""A workspace is the folder that holds one player's data: game logs, built data, the dashboard file, the video record.

Any folder with an elevendash.json in it is a workspace; `elevendash init` makes one. The code never has to live there.
Logs hold the game's account tokens, so a workspace is private: share the dashboard file, never the folder.
"""
import json
import os
import tempfile
import threading
import time

CONFIG = 'elevendash.json'
# set() reads, changes and writes the settings in one go, and config() waits while a write in this process is on: the
# app changes settings from more than one thread (an import, the phone link, a settings save)
_LOCK = threading.RLock()


def _replace(src, dest):
    """os.replace, tried again for a moment while another program has dest open (Windows refuses to replace it then)."""
    for tries_left in range(40, 0, -1):
        try:
            return os.replace(src, dest)
        except PermissionError:
            if tries_left == 1:
                raise
            time.sleep(0.05)


class NotAWorkspace(Exception):
    pass


class Workspace:
    def __init__(self, root):
        self.root = os.path.abspath(root)
        self.config_path = os.path.join(self.root, CONFIG)
        self.logs = os.path.join(self.root, 'logs')
        self.build = os.path.join(self.root, 'build')
        self.parsed = os.path.join(self.build, 'parsed.sqlite')    # what each log reads as (parsed.py); safe to delete
        self.site = os.path.join(self.root, 'site')
        self.videos = os.path.join(self.root, 'videos.json')

    def config(self):
        for tries_left in range(20, 0, -1):
            try:
                with _LOCK, open(self.config_path, encoding='utf-8') as f:
                    return json.load(f)
            except FileNotFoundError:
                return {}
            except ValueError:      # written by hand, or by an older version that wrote in place: give it a moment
                if tries_left == 1:
                    raise
                time.sleep(0.05)

    def set(self, **values):
        """Change these settings and keep the rest. The whole file is written anew beside the old one and then takes
        its place, so a crash or a full disk midway leaves the old file whole (it holds the phone key and the Quest's
        address); and two threads' changes are both kept."""
        with _LOCK:
            c = self.config()
            c.update(values)
            fd, tmp = tempfile.mkstemp(prefix=CONFIG + '.', suffix='.tmp', dir=self.root)
            try:
                with os.fdopen(fd, 'w', encoding='utf-8', newline='\n') as f:
                    json.dump(c, f, indent=1)
                    f.write('\n')
                    f.flush()
                    os.fsync(f.fileno())
                _replace(tmp, self.config_path)
            except BaseException:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                raise


def find(explicit=None):
    """The workspace named by --dir, else by ELEVENDASH_HOME, else the current folder. Raises NotAWorkspace."""
    root = os.path.abspath(explicit or os.environ.get('ELEVENDASH_HOME') or os.getcwd())
    if not os.path.isfile(os.path.join(root, CONFIG)):
        raise NotAWorkspace(f'{root} is not an elevendash workspace (it has no {CONFIG}). Run "elevendash init" there, '
                            'or pass --dir, or set ELEVENDASH_HOME.')
    return Workspace(root)


def init(root, quest=None):
    ws = Workspace(root)
    os.makedirs(ws.logs, exist_ok=True)
    if not os.path.exists(ws.config_path):
        ws.set(version=1)
    if quest:
        ws.set(quest=quest)
    return ws
