"""How far a rebuild has come (progress.py): what the patch picker's percentage is made of."""
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'src'))
from elevendash import cli, progress, sample, workspace  # noqa: E402


class Progress(unittest.TestCase):
    def test_a_build_and_its_page_go_from_nothing_to_nearly_all(self):
        """Every part of a rebuild says it is reached, in the order the shares are given, and it never goes back."""
        with tempfile.TemporaryDirectory() as tmp:
            ws = workspace.init(os.path.join(tmp, 'ws'))
            sample.write_logs(ws.logs)
            parts, at = [], []
            told = progress.steps(at.append)

            def step(part, done=0):
                parts.append(part)
                told(part, done)
            cli.do_build(ws, say=lambda *a: None, picks_only=True, step=step)
            cli.do_site(ws, say=lambda *a: None, step=step)
            self.assertEqual(list(dict.fromkeys(parts)), list(progress.START))
            self.assertEqual(at, sorted(at))
            self.assertEqual(at[0], 0)
            self.assertTrue(.9 < at[-1] < 1, at[-1])


if __name__ == '__main__':
    unittest.main()
