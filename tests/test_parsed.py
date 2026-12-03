"""What each log reads as, kept in build/parsed.sqlite (parsed.py): a build from it gives the very same data as one that
reads every log, only new or grown logs are read again, and a damaged or unusable file never stops a build.
Made-up logs only (sample.py)."""
import glob
import os
import shutil
import sqlite3
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))
from elevendash import cli, extract, fetch, parsed, sample, workspace  # noqa: E402


def data(ws):
    """Every dataset the build wrote, as bytes."""
    out = {}
    for p in sorted(glob.glob(os.path.join(ws.build, '*.json'))):
        with open(p, 'rb') as f:
            out[os.path.basename(p)] = f.read()
    return out


class Cache(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.src = os.path.join(cls.tmp.name, 'src')
        os.makedirs(cls.src)
        cls.names = sample.write_logs(cls.src)
        # the data a build makes without the file, reading every log (as before it was kept)
        ws = workspace.init(os.path.join(cls.tmp.name, 'without'))
        fetch.from_files([cls.src], ws.logs, lambda *a: None)
        ws.parsed = None
        cli.do_build(ws, say=lambda *a: None)
        cls.want = data(ws)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.ws = workspace.init(os.path.join(self.dir.name, 'ws'))
        fetch.from_files([self.src], self.ws.logs, lambda *a: None)

    def tearDown(self):
        self.dir.cleanup()

    def build(self):
        said = []
        cli.do_build(self.ws, say=said.append)
        return said

    def rows(self, sql):
        db = sqlite3.connect(self.ws.parsed)
        try:
            return db.execute(sql).fetchall()
        finally:
            db.close()

    def test_the_same_data_and_only_new_logs_read(self):
        said = self.build()
        self.assertFalse([s for s in said if 'unchanged since the last build' in s])      # the first build reads all
        self.assertEqual(data(self.ws), self.want)
        said = self.build()
        self.assertIn(f'  0 log file(s) read, {len(self.names)} unchanged since the last build.', said)
        self.assertEqual(data(self.ws), self.want)                  # byte for byte the same as reading every log
        # what it holds: one row per log, one per match, each match as the reader makes it
        self.assertEqual(sorted(n for (n,) in self.rows('SELECT name FROM logs')), sorted(self.names))
        found = [m for n in self.names for m in extract.extract_log(os.path.join(self.src, n))]
        self.assertEqual(self.rows('SELECT count(*) FROM matches')[0][0], len(found))
        self.assertEqual(self.rows('SELECT sum(points) FROM matches')[0][0],
                         sum(len(g['points']) for m in found for g in m['games']))

    def test_a_grown_or_removed_log(self):
        self.build()
        name = self.names[-1]
        p = os.path.join(self.ws.logs, name + '.xz')
        os.remove(p)
        shutil.copy2(os.path.join(self.src, name), self.ws.logs)
        with open(os.path.join(self.ws.logs, name), 'ab') as f:
            f.write(b'[01/30/2026 18:59:59] one more line\n')       # the log grew: read again
        self.assertIn(f'  1 log file(s) read, {len(self.names) - 1} unchanged since the last build.', self.build())
        self.assertEqual(data(self.ws), self.want)
        os.remove(os.path.join(self.ws.logs, self.names[0] + '.xz'))     # a log taken away: forgotten
        self.build()
        self.assertNotIn(self.names[0], [n for (n,) in self.rows('SELECT name FROM logs')])
        self.assertEqual(self.rows(f"SELECT count(*) FROM matches WHERE log = '{self.names[0]}'")[0][0], 0)

    def test_a_new_reader_reads_every_log(self):
        self.build()
        real = parsed.reader_key
        parsed.reader_key = lambda: 'another'
        try:
            said = self.build()
        finally:
            parsed.reader_key = real
        self.assertFalse([s for s in said if 'unchanged since the last build' in s])
        self.assertEqual(data(self.ws), self.want)
        self.assertEqual({k for (k,) in self.rows('SELECT reader FROM logs')}, {'another'})

    def test_a_damaged_file_is_made_again(self):
        self.build()
        with open(self.ws.parsed, 'wb') as f:
            f.write(b'not a database' * 100)
        self.build()
        self.assertEqual(data(self.ws), self.want)
        self.assertEqual(len(self.rows('SELECT name FROM logs')), len(self.names))

    def test_an_unusable_place_builds_without_it(self):
        os.makedirs(self.ws.parsed)                 # a folder where the file should be: it cannot be opened or removed
        self.build()
        self.assertEqual(data(self.ws), self.want)
        self.assertTrue(os.path.isdir(self.ws.parsed))

    def test_a_share_build_uses_it_and_leaves_the_data(self):
        self.build()
        before = data(self.ws)
        with sqlite3.connect(self.ws.parsed) as db:
            date, start = db.execute('SELECT date, start FROM matches WHERE ai = 1 LIMIT 1').fetchone()
        db.close()
        out = os.path.join(self.dir.name, 'share')
        cli.do_build(self.ws, say=lambda *a: None, only=[f'{date} {start}'], out=out)
        self.assertTrue(os.path.exists(os.path.join(out, 'matches.json')))
        self.assertFalse(os.path.exists(os.path.join(out, 'parsed.sqlite')))       # kept with the workspace's data
        self.assertEqual(data(self.ws), before)


if __name__ == '__main__':
    unittest.main()
