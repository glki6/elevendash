"""What each log reads as, kept in an SQLite file (build/parsed.sqlite), so that a build reads only the logs that are
new or have grown since the last build and takes the rest from the file. Reading a log (unpacking it, then the reader
and the log check) is most of a build's time; taking it from the file is several times faster.

A log is read again when its unpacked length changes (a log only grows) or when the code that reads logs changes. The
file holds only what a build makes of the logs anyway: no log lines, no account details or tokens. It is safe to
delete at any time; the next build reads every log again and writes it anew. If the file cannot be opened or written,
the build reads every log, as before.

Tables, for anyone who wants to look at their history with an SQLite tool:
  logs     one row per log: name (as the game named it), size (unpacked bytes), reader (which code read it),
           read_at, problems (what the log check found, JSON)
  matches  one row per match: log, n (its place in the log), date, start, end, ai (1 against the AI), difficulty,
           you (A or B), hand, games, games_won, points, data (the match as the reader makes it: JSON, zlib-packed)
"""
import hashlib
import json
import os
import sqlite3
import time
import zlib

from . import __version__, extract, health, logstore

SCHEMA = 2
NAME = 'parsed.sqlite'
TABLES = """
CREATE TABLE logs (name TEXT PRIMARY KEY, size INTEGER NOT NULL, reader TEXT NOT NULL, read_at TEXT NOT NULL,
                   problems TEXT NOT NULL);
CREATE TABLE matches (log TEXT NOT NULL, n INTEGER NOT NULL, date TEXT, start TEXT, "end" TEXT, ai INTEGER,
                      difficulty INTEGER, patch TEXT, legacy_ai INTEGER, you TEXT, hand TEXT, games INTEGER, games_won INTEGER, points INTEGER,
                      data BLOB NOT NULL, PRIMARY KEY (log, n));
"""


def reader_key():
    """Which code read the logs: a hash of the source of the modules that read them, so any change there reads every
    log again. In the Windows app the sources are not files; there the version stands in (every release changes it)."""
    h = hashlib.sha256(f'schema {SCHEMA}'.encode())
    for mod in (extract, health, logstore):
        try:
            with open(mod.__file__, 'rb') as f:
                h.update(f.read())
        except (OSError, TypeError):
            h.update(__version__.encode())
    return h.hexdigest()[:16]


def _won(m):
    you = 0 if m.get('you') != 'B' else 1
    return sum(1 for g in m.get('games') or [] if len(g.get('score') or []) == 2 and g['score'][you] > g['score'][1 - you])


class Cache:
    """The file, open for one build. read() gives what a log reads as; counts: logs read, logs taken from the file."""

    def __init__(self, file):
        self.file = file
        self.key = reader_key()
        self.read_n = self.kept_n = 0
        self.db = None
        try:
            os.makedirs(os.path.dirname(os.path.abspath(file)), exist_ok=True)
            self.db = self._open()
        except (sqlite3.Error, OSError):
            try:                        # a damaged file: start it again
                if os.path.exists(file):
                    os.remove(file)
                self.db = self._open()
            except (sqlite3.Error, OSError):
                self.db = None          # build without it

    def _open(self):
        db = sqlite3.connect(self.file, timeout=30)
        try:
            if db.execute('PRAGMA user_version').fetchone()[0] != SCHEMA:
                db.executescript('DROP TABLE IF EXISTS matches; DROP TABLE IF EXISTS logs;' + TABLES
                                 + f'PRAGMA user_version = {SCHEMA};')
            db.execute('SELECT count(*) FROM logs').fetchone()
        except BaseException:
            db.close()
            raise
        return db

    def read(self, path):
        """(matches, problems) for the log at path: from the file when the log has not changed since it was read,
        else read now (extract_log, then health.check_log) and kept. A log that cannot be read raises, as
        extract_log does, and nothing is kept for it."""
        name = logstore.name_of(path)
        try:
            size = logstore.size(path)
        except OSError:
            size = None
        if self.db is not None and size is not None:
            try:
                row = self.db.execute('SELECT size, reader, problems FROM logs WHERE name = ?', (name,)).fetchone()
                if row and row[0] == size and row[1] == self.key:
                    found = [json.loads(zlib.decompress(d)) for (d,) in
                             self.db.execute('SELECT data FROM matches WHERE log = ? ORDER BY n', (name,))]
                    self.kept_n += 1
                    return found, json.loads(row[2])
            except (sqlite3.Error, zlib.error, ValueError):
                pass                    # read it again below
        found = extract.extract_log(path)
        bad = health.check_log(path, found)
        self.read_n += 1
        if self.db is not None and size is not None:
            try:
                if logstore.size(path) == size:      # not replaced while it was read
                    self._keep(name, size, found, bad)
            except (sqlite3.Error, OSError, TypeError, ValueError):
                pass
        return found, bad

    def _keep(self, name, size, found, bad):
        rows = []
        for i, m in enumerate(found):
            games = m.get('games') or []
            rows.append((name, i, m.get('date'), m.get('start'), m.get('end'), int(bool(m.get('ai'))),
                         m.get('difficulty'), m.get('patch'), m.get('legacyAI'), m.get('you'), m.get('hand'), len(games), _won(m),
                         sum(len(g.get('points') or []) for g in games),
                         zlib.compress(json.dumps(m, separators=(',', ':')).encode('utf-8'), 1)))
        with self.db:                   # one transaction: the log and its matches together, or neither
            self.db.execute('DELETE FROM matches WHERE log = ?', (name,))
            self.db.execute('INSERT OR REPLACE INTO logs VALUES (?, ?, ?, ?, ?)',
                            (name, size, self.key, time.strftime('%Y-%m-%d %H:%M:%S'), json.dumps(bad, ensure_ascii=False)))
            self.db.executemany('INSERT INTO matches VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)', rows)

    def keep_only(self, names):
        """Forget logs no longer in the folder (removed, or the workspace restored from an older backup)."""
        if self.db is None:
            return
        names = set(names)
        try:
            gone = [n for (n,) in self.db.execute('SELECT name FROM logs') if n not in names]
            with self.db:
                for n in gone:
                    self.db.execute('DELETE FROM matches WHERE log = ?', (n,))
                    self.db.execute('DELETE FROM logs WHERE name = ?', (n,))
        except sqlite3.Error:
            pass

    def close(self):
        if self.db is not None:
            self.db.close()
            self.db = None


def read(path, cache=None):
    """(matches, problems) for one log, through the cache when there is one."""
    if cache is not None:
        return cache.read(path)
    found = extract.extract_log(path)
    return found, health.check_log(path, found)
