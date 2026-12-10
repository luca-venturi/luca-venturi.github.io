"""The browser code that needs no browser: daily puzzles, the puzzle stock and
the page text.

Runs ``node --test tools/web.test.mjs`` (skipped when Node.js is missing). The
page itself (opening, reloads, the panel, layout) is checked by hand in a
browser.
"""

import os
import shutil
import subprocess
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "Node.js is not installed")
class WebTest(unittest.TestCase):
    def test_web_code(self):
        out = subprocess.run([NODE, "--test", os.path.join(ROOT, "tools", "web.test.mjs")],
                             capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)


if __name__ == "__main__":
    unittest.main()
