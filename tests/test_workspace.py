"""The workspace's settings file (elevendash.json): changes from many threads are all kept, and a write that fails midway
leaves the file as it was."""
import json
import os
import sys
import tempfile
import threading
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'src'))
from elevendash import workspace  # noqa: E402


class Settings(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = workspace.init(self.tmp.name, quest='192.0.2.1:8090')

    def tearDown(self):
        self.tmp.cleanup()

    def test_threads_changing_different_settings_all_keep_theirs(self):
        """The app changes settings from an import, the phone link and a settings save at once; each set() used to
        read, change and write the file on its own, so one thread could write over another's change."""
        def change(k):
            for i in range(40):
                self.ws.set(**{k: i})
        threads = [threading.Thread(target=change, args=(f'k{n}',)) for n in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(60)
        c = self.ws.config()
        self.assertEqual({k: c.get(k) for k in (f'k{n}' for n in range(6))}, {f'k{n}': 39 for n in range(6)})
        self.assertEqual(c['quest'], '192.0.2.1:8090')

    def test_a_write_that_fails_midway_leaves_the_file_whole(self):
        """A crash or a full disk while the file is written: it used to be opened for writing in place, so it was left
        cut short (the phone key and the Quest's address lost, and every command failing on it)."""
        before = self.ws.config()

        def half(obj, f, **kw):
            f.write('{"version": 1, "qu')
            raise OSError(28, 'No space left on device')
        with mock.patch.object(workspace.json, 'dump', half):
            with self.assertRaises(OSError):
                self.ws.set(hand='left')
        with open(self.ws.config_path, encoding='utf-8') as f:
            self.assertEqual(json.load(f), before)
        self.assertEqual(sorted(os.listdir(self.tmp.name)), ['elevendash.json', 'logs'])     # nothing half-written left
        self.ws.set(hand='left')
        self.assertEqual(self.ws.config(), dict(before, hand='left'))


if __name__ == '__main__':
    unittest.main()
