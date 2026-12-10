"""The examples of docs/difficulty.html must match the solver.

Runs ``node tools/check-tiers.mjs`` (skipped when Node.js is missing): every
mark an example shows must be found at its tier's level, not at the level below,
and not with its tier switched off. If techniques move between levels, this test
says which examples to update.
"""

import os
import shutil
import subprocess
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
NODE = shutil.which("node")


@unittest.skipUnless(NODE, "Node.js is not installed")
class TierExamplesTest(unittest.TestCase):
    def test_examples_match_the_solver(self):
        out = subprocess.run([NODE, os.path.join(ROOT, "tools", "check-tiers.mjs")],
                             capture_output=True, text=True, cwd=ROOT)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)


if __name__ == "__main__":
    unittest.main()
