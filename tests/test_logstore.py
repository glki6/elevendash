"""Logs kept compressed (logstore): nothing lost, the same matches, the same names, and safe when a step fails.
Made-up logs only (sample.py)."""
import gzip
import json
import os
import shutil
import sys
import tempfile
import unittest
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elevendash import backup, cli, extract, fetch, health, logstore, sample, workspace  # noqa: E402
from fake_quest import FakeQuest  # noqa: E402


class Logs(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.src = tempfile.TemporaryDirectory()
        cls.names = sample.write_logs(cls.src.name)

    @classmethod
    def tearDownClass(cls):
        cls.src.cleanup()

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = os.path.join(self.tmp.name, 'logs')
        os.makedirs(self.dir)

    def tearDown(self):
        self.tmp.cleanup()

    def raw(self, name):
        with open(os.path.join(self.src.name, name), 'rb') as f:
            return f.read()

    def copy(self, name):
        shutil.copy2(os.path.join(self.src.name, name), self.dir)


class Compress(Logs):
    def test_compress_keeps_every_byte(self):
        name = self.names[0]
        self.copy(name)
        when = os.path.getmtime(os.path.join(self.dir, name))
        before, after = logstore.compress(self.dir, name)
        self.assertEqual(os.listdir(self.dir), [name + '.gz'])
        p = os.path.join(self.dir, name + '.gz')
        with gzip.open(p, 'rb') as f:
            self.assertEqual(f.read(), self.raw(name))
        self.assertEqual((before, logstore.size(p)), (len(self.raw(name)), len(self.raw(name))))
        self.assertLess(after, before / 4)
        self.assertEqual(int(os.path.getmtime(p)), int(when))       # the log keeps its own time
        # read as before: the same matches, under the game's own name
        plain = extract.extract_log(os.path.join(self.src.name, name))
        packed = extract.extract_log(p)
        self.assertEqual(packed, plain)
        self.assertEqual({m['log'] for m in packed}, {name})
        self.assertEqual(health.check_log(p, packed), health.check_log(os.path.join(self.src.name, name), plain))
        # a path by the game's name finds the compressed copy (as scripts that join the folder and a name do)
        self.assertEqual(extract.extract_log(os.path.join(self.dir, name)), plain)
        self.assertEqual((logstore.names(self.dir), logstore.stored_size(self.dir, name)), ([name], len(self.raw(name))))

    def test_a_copy_that_does_not_read_back_is_not_used(self):
        name = self.names[0]
        self.copy(name)
        real = logstore._digest

        def wrong(f):                   # the compressed copy reads back other than the log
            n, d = real(f)
            return n, bytes([d[0] ^ 1]) + d[1:]
        logstore._digest = wrong
        try:
            with self.assertRaises(OSError):
                logstore.compress(self.dir, name)
        finally:
            logstore._digest = real
        self.assertEqual(os.listdir(self.dir), [name])           # the log as it was, and nothing half-written
        with open(os.path.join(self.dir, name), 'rb') as f:
            self.assertEqual(f.read(), self.raw(name))
        said = []
        self.assertEqual(logstore.compress_all(self.dir, said.append)['logs'], 1)     # the next import tries again
        self.assertEqual(os.listdir(self.dir), [name + '.gz'])

    def test_both_copies_left_by_a_stopped_compression(self):
        a, b = self.names[:2]
        self.copy(a)
        logstore.compress(self.dir, a)
        self.copy(a)                                    # the same log again, plain: the plain one goes
        self.copy(b)
        logstore.compress(self.dir, b)
        with open(os.path.join(self.dir, b), 'wb') as f:
            f.write(self.raw(b)[:1000])                 # a shorter plain copy: the longer is read, and both stay
        open(os.path.join(self.dir, b + '.gz.part'), 'wb').close()
        self.assertEqual(logstore.path(self.dir, b), os.path.join(self.dir, b + '.gz'))
        self.assertEqual(logstore.names(self.dir), sorted([a, b]))
        logstore.compress_all(self.dir)
        self.assertEqual(sorted(os.listdir(self.dir)), sorted([a + '.gz', b, b + '.gz']))
        # a longer plain copy (the log grew, and the compression after the copy was stopped): it is compressed
        with open(os.path.join(self.dir, b), 'wb') as f:
            f.write(self.raw(b) + b'more\n')
        self.assertEqual(logstore.path(self.dir, b), os.path.join(self.dir, b))
        logstore.compress_all(self.dir)
        self.assertEqual(sorted(os.listdir(self.dir)), sorted([a + '.gz', b + '.gz']))
        self.assertEqual(logstore.size(os.path.join(self.dir, b + '.gz')), len(self.raw(b)) + 5)

    def test_not_logs_are_left_alone(self):
        for n in ('notes.txt', 'ALL-x.log', 'ALL-01.05.2026.6.30.00.PM.log.bak'):
            open(os.path.join(self.dir, n), 'w').close()
        self.assertEqual(logstore.names(self.dir), [])
        self.assertEqual(logstore.compress_all(self.dir)['logs'], 0)
        self.assertEqual(len(os.listdir(self.dir)), 3)


class Import(Logs):
    def test_from_the_quest_compressed_and_only_what_grew(self):
        name = self.names[0]
        old = self.names[1]
        self.copy(old)                                  # a log copied in before logs were kept compressed
        q = FakeQuest({'logs/' + name: self.raw(name)[:50000]})
        try:
            said = []
            self.assertEqual(fetch.from_quest(q.host, self.dir, said.append), [name])
            self.assertEqual(sorted(os.listdir(self.dir)), sorted([name + '.gz', old + '.gz']))
            self.assertTrue(any('Compressed 1 log' in s for s in said))
            self.assertEqual(fetch.from_quest(q.host, self.dir, lambda *a: None), [])     # nothing new
            q.put('logs/' + name, self.raw(name))       # the game went on: the longer log is taken
            self.assertEqual(fetch.from_quest(q.host, self.dir, lambda *a: None), [name])
            with gzip.open(os.path.join(self.dir, name + '.gz'), 'rb') as f:
                self.assertEqual(f.read(), self.raw(name))
            self.assertEqual(sorted(os.listdir(self.dir)), sorted([name + '.gz', old + '.gz']))
            self.assertEqual({m for m, _, _ in q.requests}, {'GET'})
        finally:
            q.close()

    def test_from_files(self):
        got = fetch.from_files([self.src.name], self.dir, lambda *a: None)
        self.assertEqual(sorted(got), sorted(self.names))
        self.assertEqual(sorted(os.listdir(self.dir)), sorted(n + '.gz' for n in self.names))
        self.assertEqual(fetch.from_files([self.src.name], self.dir, lambda *a: None), [])


class Workspace(unittest.TestCase):
    """A whole workspace with its logs compressed: the same dashboard data, the same count, and a backup that holds
    the plain logs and restores them compressed."""

    def test_build_count_and_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            plain = workspace.init(os.path.join(tmp, 'plain'))
            names = sample.write_logs(plain.logs)
            packed = workspace.init(os.path.join(tmp, 'packed'))
            fetch.from_files([plain.logs], packed.logs, lambda *a: None)
            self.assertEqual(sorted(os.listdir(packed.logs)), sorted(n + '.gz' for n in names))
            self.assertEqual(cli.log_count(packed), len(names))
            for ws in (plain, packed):
                cli.do_build(ws, say=lambda *a: None)
            for ds in ('matches', 'sessions', 'plan', 'summary'):
                with open(os.path.join(plain.build, ds + '.json'), encoding='utf-8') as a, \
                        open(os.path.join(packed.build, ds + '.json'), encoding='utf-8') as b:
                    self.assertEqual(json.load(a)['rows'], json.load(b)['rows'], ds)
            out, info = backup.make(packed, os.path.join(tmp, 'b.zip'))
            with zipfile.ZipFile(out) as z:
                held = sorted(n[5:] for n in z.namelist() if n.startswith('logs/'))
                self.assertEqual(held, sorted(names))                      # plain logs, as any version reads them
                with open(os.path.join(plain.logs, names[0]), 'rb') as f:
                    self.assertEqual(z.read('logs/' + names[0]), f.read())
            backup.restore(out, os.path.join(tmp, 'back'), say=lambda *a: None)
            back = workspace.find(os.path.join(tmp, 'back'))
            self.assertEqual(sorted(os.listdir(back.logs)), sorted(n + '.gz' for n in names))


if __name__ == '__main__':
    unittest.main()
