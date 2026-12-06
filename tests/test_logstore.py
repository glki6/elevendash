"""Logs kept compressed (logstore): nothing lost, the same matches, the same names, and safe when a step fails.
Logs kept as .gz by 1.2 are repacked as .xz the same way. Made-up logs only (sample.py)."""
import contextlib
import gzip
import io
import json
import lzma
import os
import shutil
import sys
import tempfile
import unittest
import zipfile
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from elevendash import backup, cli, extract, fetch, health, logstore, sample, workspace  # noqa: E402
from fake_quest import FakeQuest  # noqa: E402


def as_gz(src, dest_dir):
    """A log kept the way 1.2.0 and 1.2.1 kept it: one gzip member, ALL-….log.gz, with the log's own time."""
    name = os.path.basename(src)
    dest = os.path.join(dest_dir, name + '.gz')
    st = os.stat(src)
    with open(src, 'rb') as f, open(dest, 'wb') as raw:
        with gzip.GzipFile(filename=name, mode='wb', fileobj=raw, compresslevel=6, mtime=int(st.st_mtime)) as z:
            z.write(f.read())
    os.utime(dest, (st.st_atime, st.st_mtime))
    return dest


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

    def unpacked(self, p):
        with logstore.open_bytes(p) as f:
            return f.read()


class Compress(Logs):
    def test_compress_keeps_every_byte(self):
        name = self.names[0]
        self.copy(name)
        when = os.path.getmtime(os.path.join(self.dir, name))
        before, after = logstore.compress(self.dir, name)
        self.assertEqual(os.listdir(self.dir), [name + '.xz'])
        p = os.path.join(self.dir, name + '.xz')
        with lzma.open(p, 'rb') as f:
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

    def test_xz_length_read_from_its_index(self):
        p = os.path.join(self.dir, 'x.xz')
        logs = self.raw(self.names[0])
        for data, extra in ((b'', b''), (b'one line\n', b''), (logs, b''), (logs, b'\0' * 8),     # stream padding
                            (logs * 3, b'')):
            with open(p, 'wb') as f:
                f.write(lzma.compress(data) + extra)
            self.assertEqual(logstore.size(p), len(data))
        with open(p, 'wb') as f:                        # two streams one after the other: both count
            f.write(lzma.compress(logs) + lzma.compress(b'tail\n'))
        self.assertEqual(logstore.size(p), len(logs) + 5)
        with open(p, 'wb') as f:
            f.write(b'not xz at all, but long enough to have a footer')
        with self.assertRaises(ValueError):
            logstore._xz_size(p)

    def test_a_copy_that_does_not_read_back_is_not_used(self):
        name = self.names[0]
        self.copy(name)
        real = logstore._digest

        def wrong(f, limit=None):       # the compressed copy reads back other than the log
            n, d = real(f, limit)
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
        self.assertEqual(os.listdir(self.dir), [name + '.xz'])

    def test_both_copies_left_by_a_stopped_compression(self):
        a, b = self.names[:2]
        self.copy(a)
        logstore.compress(self.dir, a)
        self.copy(a)                                    # the same log again, plain: the plain one goes
        self.copy(b)
        logstore.compress(self.dir, b)
        with open(os.path.join(self.dir, b), 'wb') as f:
            f.write(self.raw(b)[:1000])                 # a shorter plain copy: the longer is read, and both stay
        open(os.path.join(self.dir, b + '.xz.part'), 'wb').close()
        open(os.path.join(self.dir, b + '.gz.part'), 'wb').close()
        self.assertEqual(logstore.path(self.dir, b), os.path.join(self.dir, b + '.xz'))
        self.assertEqual(logstore.names(self.dir), sorted([a, b]))
        logstore.compress_all(self.dir)
        self.assertEqual(sorted(os.listdir(self.dir)), sorted([a + '.xz', b, b + '.xz']))
        # a longer plain copy (the log grew, and the compression after the copy was stopped): it is compressed
        with open(os.path.join(self.dir, b), 'wb') as f:
            f.write(self.raw(b) + b'more\n')
        self.assertEqual(logstore.path(self.dir, b), os.path.join(self.dir, b))
        logstore.compress_all(self.dir)
        self.assertEqual(sorted(os.listdir(self.dir)), sorted([a + '.xz', b + '.xz']))
        self.assertEqual(logstore.size(os.path.join(self.dir, b + '.xz')), len(self.raw(b)) + 5)

    def test_a_damaged_compressed_copy(self):
        """A compressed copy cut short (a crash or a full disk as it was written) has no length. It is not read over a
        plain copy, it does not stop an import, a build or the packing, and the plain copy is compressed again over
        it. Reading it used to raise EOFError, which only OSError was caught for: every import and build stopped."""
        a, b = self.names[:2]
        self.copy(a)
        for n in (a, b):
            packed = lzma.compress(self.raw(n))
            with open(os.path.join(self.dir, n + '.xz'), 'wb') as f:
                f.write(packed[:len(packed) // 2])
        with self.assertRaises(OSError):
            logstore.size(os.path.join(self.dir, b + '.xz'))
        self.assertEqual(logstore.path(self.dir, a), os.path.join(self.dir, a))     # the plain copy, not the damaged one
        self.assertEqual(logstore.stored_size(self.dir, a), len(self.raw(a)))
        self.assertEqual(logstore.stored_size(self.dir, b), -1)                    # none to read: the next import fetches it again
        self.assertEqual(logstore.names(self.dir), sorted([a, b]))
        said = []
        self.assertEqual(logstore.compress_all(self.dir, said.append)['logs'], 1)
        self.assertEqual(sorted(os.listdir(self.dir)), sorted([a + '.xz', b + '.xz']))
        self.assertEqual(self.unpacked(os.path.join(self.dir, a + '.xz')), self.raw(a))

    def test_stopped_partway_leaves_every_log_as_it_was(self):
        for n in self.names[:3]:
            self.copy(n)
        asked = []

        def stop():                     # once the first log is done: asked before the second, then after each chunk
            if not any(n.endswith('.xz') for n in os.listdir(self.dir)):
                return False
            asked.append(1)
            return len(asked) >= 3      # true after its second chunk: partway through the second log
        logstore.CHUNK, chunk = 64 * 1024, logstore.CHUNK          # small chunks, so it is asked partway through a log
        try:
            done = logstore.compress_all(self.dir, stop=stop)
        finally:
            logstore.CHUNK = chunk
        self.assertTrue(done['stopped'])
        self.assertEqual(done['logs'], 1)
        self.assertEqual(sorted(os.listdir(self.dir)), sorted([self.names[0] + '.xz', self.names[1], self.names[2]]))
        for n in self.names[:3]:                        # nothing half-written, nothing lost
            self.assertEqual(self.unpacked(logstore.path(self.dir, n)), self.raw(n))
        self.assertTrue(logstore.to_pack(self.dir))
        done = logstore.compress_all(self.dir)          # the next one goes on from there
        self.assertEqual((done['logs'], done['stopped']), (2, False))
        self.assertEqual(sorted(os.listdir(self.dir)), sorted(n + '.xz' for n in self.names[:3]))
        self.assertFalse(logstore.to_pack(self.dir))

    def test_not_logs_are_left_alone(self):
        for n in ('notes.txt', 'ALL-x.log', 'ALL-01.05.2026.6.30.00.PM.log.bak', 'ALL-01.05.2026.6.30.00.PM.log.zst'):
            open(os.path.join(self.dir, n), 'w').close()
        self.assertEqual(logstore.names(self.dir), [])
        self.assertEqual(logstore.compress_all(self.dir)['logs'], 0)
        self.assertEqual(len(os.listdir(self.dir)), 4)


class Repack(Logs):
    """Logs kept as .gz by 1.2.0 and 1.2.1 become .xz, each checked against its .gz first."""

    def test_gz_logs_are_repacked(self):
        for n in self.names:
            as_gz(os.path.join(self.src.name, n), self.dir)
        when = {n: int(os.path.getmtime(os.path.join(self.src.name, n))) for n in self.names}
        before = {n: extract.extract_log(os.path.join(self.dir, n + '.gz')) for n in self.names}
        self.assertEqual(logstore.names(self.dir), sorted(self.names))      # read as they are
        said = []
        done = logstore.compress_all(self.dir, said.append)
        self.assertEqual((done['logs'], done['repacked']), (0, len(self.names)))
        self.assertLess(done['now'], done['was'])
        self.assertTrue(any(s.startswith('  Repacked') and 'nothing lost' in s for s in said), said)
        self.assertEqual(sorted(os.listdir(self.dir)), sorted(n + '.xz' for n in self.names))
        for n in self.names:
            p = os.path.join(self.dir, n + '.xz')
            self.assertEqual(self.unpacked(p), self.raw(n))
            self.assertEqual(int(os.path.getmtime(p)), when[n])
            self.assertEqual(extract.extract_log(p), before[n])
        self.assertEqual(logstore.compress_all(self.dir)['repacked'], 0)    # nothing left to do

    def test_a_repack_that_does_not_read_back_leaves_the_gz(self):
        name = self.names[0]
        gz = as_gz(os.path.join(self.src.name, name), self.dir)
        with open(gz, 'rb') as f:
            kept = f.read()
        real = logstore._digest

        def wrong(f, limit=None):
            n, d = real(f, limit)
            return n, bytes([d[0] ^ 1]) + d[1:]
        logstore._digest = wrong
        try:
            said = []
            self.assertEqual(logstore.compress_all(self.dir, said.append)['repacked'], 0)
            self.assertTrue(any('kept as it was' in s for s in said), said)
        finally:
            logstore._digest = real
        self.assertEqual(os.listdir(self.dir), [name + '.gz'])
        with open(gz, 'rb') as f:
            self.assertEqual(f.read(), kept)

    def test_a_log_that_grew_after_it_was_kept_as_gz(self):
        name = self.names[0]
        short = os.path.join(self.tmp.name, name)
        with open(short, 'wb') as f:
            f.write(self.raw(name)[:20000])
        as_gz(short, self.dir)                          # kept by 1.2 while the game was still writing it
        self.copy(name)                                 # the longer log, just imported
        self.assertEqual(logstore.path(self.dir, name), os.path.join(self.dir, name))
        logstore.compress(self.dir, name)
        self.assertEqual(os.listdir(self.dir), [name + '.xz'])          # the older .gz goes, as 1.2 replaced it
        self.assertEqual(self.unpacked(os.path.join(self.dir, name + '.xz')), self.raw(name))

    def test_both_copies_left_by_a_stopped_repack(self):
        a, b = self.names[:2]
        for n in (a, b):
            as_gz(os.path.join(self.src.name, n), self.dir)
        logstore.repack(self.dir, a)
        as_gz(os.path.join(self.src.name, a), self.dir)     # stopped before the .gz went: the same log twice
        with open(os.path.join(self.dir, b + '.xz'), 'wb') as f:      # an .xz that does not hold the .gz: both stay
            f.write(lzma.compress(b'x' * len(self.raw(b)) + b'more\n'))
        logstore.compress_all(self.dir)
        self.assertEqual(sorted(os.listdir(self.dir)), sorted([a + '.xz', b + '.gz', b + '.xz']))
        self.assertEqual(self.unpacked(os.path.join(self.dir, a + '.xz')), self.raw(a))
        with open(os.path.join(self.dir, b + '.xz'), 'wb') as f:      # an .xz that holds it and more: the .gz goes
            f.write(lzma.compress(self.raw(b) + b'more\n'))
        logstore.compress_all(self.dir)
        self.assertEqual(sorted(os.listdir(self.dir)), sorted([a + '.xz', b + '.xz']))

    def test_the_longest_copy_is_read(self):
        name = self.names[0]
        as_gz(os.path.join(self.src.name, name), self.dir)
        with open(os.path.join(self.dir, name + '.xz'), 'wb') as f:
            f.write(lzma.compress(self.raw(name)[:5000]))
        self.assertEqual(logstore.path(self.dir, name), os.path.join(self.dir, name + '.gz'))
        self.assertEqual(logstore.stored_size(self.dir, name), len(self.raw(name)))


class Import(Logs):
    def test_from_the_quest_compressed_and_only_what_grew(self):
        name = self.names[0]
        old = self.names[1]
        self.copy(old)                                  # a log copied in before logs were kept compressed
        q = FakeQuest({'logs/' + name: self.raw(name)[:50000]})
        try:
            said = []
            self.assertEqual(fetch.from_quest(q.host, self.dir, said.append), [name])
            self.assertEqual(sorted(os.listdir(self.dir)), sorted([name + '.xz', old + '.xz']))
            self.assertTrue(any('Compressed 1 log' in s for s in said))
            self.assertEqual(fetch.from_quest(q.host, self.dir, lambda *a: None), [])     # nothing new
            q.put('logs/' + name, self.raw(name))       # the game went on: the longer log is taken
            self.assertEqual(fetch.from_quest(q.host, self.dir, lambda *a: None), [name])
            with lzma.open(os.path.join(self.dir, name + '.xz'), 'rb') as f:
                self.assertEqual(f.read(), self.raw(name))
            self.assertEqual(sorted(os.listdir(self.dir)), sorted([name + '.xz', old + '.xz']))
            self.assertEqual({m for m, _, _ in q.requests}, {'GET'})
        finally:
            q.close()

    def test_a_gz_log_that_grew_on_the_quest(self):
        name = self.names[0]
        short = os.path.join(self.tmp.name, name)
        with open(short, 'wb') as f:
            f.write(self.raw(name)[:50000])
        as_gz(short, self.dir)                          # kept by 1.2
        q = FakeQuest({'logs/' + name: self.raw(name)})
        try:
            self.assertEqual(fetch.from_quest(q.host, self.dir, lambda *a: None), [name])
            self.assertEqual(os.listdir(self.dir), [name + '.xz'])
            self.assertEqual(self.unpacked(os.path.join(self.dir, name + '.xz')), self.raw(name))
            self.assertEqual(fetch.from_quest(q.host, self.dir, lambda *a: None), [])     # nothing new
        finally:
            q.close()

    def test_from_files(self):
        got = fetch.from_files([self.src.name], self.dir, lambda *a: None)
        self.assertEqual(sorted(got), sorted(self.names))
        self.assertEqual(sorted(os.listdir(self.dir)), sorted(n + '.xz' for n in self.names))
        self.assertEqual(fetch.from_files([self.src.name], self.dir, lambda *a: None), [])

    def test_copied_plain_to_be_read_first(self):
        """pack=False, as the app and `elevendash update` copy: plain logs, read the same, compressed after."""
        got = fetch.from_files([self.src.name], self.dir, lambda *a: None, pack=False)
        self.assertEqual(sorted(got), sorted(self.names))
        self.assertEqual(sorted(os.listdir(self.dir)), sorted(self.names))
        self.assertTrue(logstore.to_pack(self.dir))
        self.assertEqual(fetch.from_files([self.src.name], self.dir, lambda *a: None, pack=False), [])  # nothing new
        self.assertEqual(logstore.compress_all(self.dir)['logs'], len(self.names))
        self.assertEqual(sorted(os.listdir(self.dir)), sorted(n + '.xz' for n in self.names))
        self.assertFalse(logstore.to_pack(self.dir))


class Workspace(unittest.TestCase):
    """A whole workspace with its logs compressed: the same dashboard data, the same count, and a backup that holds
    the plain logs and restores them compressed. A workspace kept by 1.2 (.gz) reads the same."""

    def test_build_count_and_backup(self):
        with tempfile.TemporaryDirectory() as tmp:
            plain = workspace.init(os.path.join(tmp, 'plain'))
            names = sample.write_logs(plain.logs)
            packed = workspace.init(os.path.join(tmp, 'packed'))
            fetch.from_files([plain.logs], packed.logs, lambda *a: None)
            self.assertEqual(sorted(os.listdir(packed.logs)), sorted(n + '.xz' for n in names))
            self.assertEqual(cli.log_count(packed), len(names))
            old = workspace.init(os.path.join(tmp, 'old'))
            for n in names:
                as_gz(os.path.join(plain.logs, n), old.logs)
            for ws in (plain, packed, old):
                cli.do_build(ws, say=lambda *a: None)
            for ds in ('matches', 'sessions', 'plan', 'summary'):
                with open(os.path.join(plain.build, ds + '.json'), encoding='utf-8') as a:
                    want = json.load(a)['rows']
                for ws in (packed, old):
                    with open(os.path.join(ws.build, ds + '.json'), encoding='utf-8') as b:
                        self.assertEqual(want, json.load(b)['rows'], ds)
            out, info = backup.make(packed, os.path.join(tmp, 'b.zip'))
            with zipfile.ZipFile(out) as z:
                held = sorted(n[5:] for n in z.namelist() if n.startswith('logs/'))
                self.assertEqual(held, sorted(names))                      # plain logs, as any version reads them
                with open(os.path.join(plain.logs, names[0]), 'rb') as f:
                    self.assertEqual(z.read('logs/' + names[0]), f.read())
            backup.restore(out, os.path.join(tmp, 'back'), say=lambda *a: None)
            back = workspace.find(os.path.join(tmp, 'back'))
            self.assertEqual(sorted(os.listdir(back.logs)), sorted(n + '.xz' for n in names))

    def test_update_writes_the_dashboard_then_compresses(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = workspace.init(os.path.join(tmp, 'ws'))
            names = sample.write_logs(ws.logs)          # plain, as an import that reads first leaves them
            seen = []
            real = logstore.compress_all

            def spy(logs_dir, say=None, stop=None):
                seen.append(os.path.isfile(os.path.join(ws.site, 'index.html')))
                return real(logs_dir, say, stop)
            with mock.patch.object(logstore, 'compress_all', spy), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(['--dir', ws.root, 'update', '--offline', '--no-videos']), 0)
            self.assertEqual(seen, [True])              # once, and after the dashboard was written
            self.assertEqual(sorted(os.listdir(ws.logs)), sorted(n + '.xz' for n in names))

    def test_restore_builds_then_compresses(self):
        with tempfile.TemporaryDirectory() as tmp:
            ws = workspace.init(os.path.join(tmp, 'ws'))
            names = sample.write_logs(ws.logs)
            out, _ = backup.make(ws, os.path.join(tmp, 'b.zip'))
            seen = []
            real = logstore.compress_all

            def spy(logs_dir, say=None, stop=None):
                seen.append(os.path.isfile(os.path.join(tmp, 'back', 'site', 'index.html')))
                return real(logs_dir, say, stop)
            with mock.patch.object(logstore, 'compress_all', spy), contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main(['restore', out, os.path.join(tmp, 'back')]), 0)
            self.assertEqual(seen, [True])
            back = workspace.find(os.path.join(tmp, 'back'))
            self.assertEqual(sorted(os.listdir(back.logs)), sorted(n + '.xz' for n in names))


if __name__ == '__main__':
    unittest.main()
