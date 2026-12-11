"""The page's scripts parse. app.js reaches only the running app's page (the static site, which the page test loads,
never holds it), so a slip there would show in no other test."""
import glob
import os
import shutil
import subprocess
import unittest

WEB = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src', 'elevendash', 'web')


@unittest.skipUnless(shutil.which('node'), 'needs Node.js')
class Scripts(unittest.TestCase):
    def test_every_script_parses(self):
        scripts = sorted(glob.glob(os.path.join(WEB, '*.js')))
        self.assertIn('app.js', [os.path.basename(p) for p in scripts])
        for p in scripts:
            with self.subTest(os.path.basename(p)):
                r = subprocess.run(['node', '--check', p], capture_output=True, encoding='utf-8', errors='replace')
                self.assertEqual(r.returncode, 0, r.stderr[-800:])


if __name__ == '__main__':
    unittest.main()
