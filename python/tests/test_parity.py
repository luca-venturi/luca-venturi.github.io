"""The website runs js/engine/*.js; this checks it behaves exactly like Python.

Runs ``node tools/engine-cli.mjs batch`` (skipped when Node.js is missing) and
compares, for the same inputs: random numbers, board structure, the marks found
by the solver at each level, grades, and generated puzzles.
"""

import json
import os
import shutil
import subprocess
import unittest

from slitherlink.generator import generate
from slitherlink.grids import make_grid
from slitherlink.rng import Rng
from slitherlink.solver import Contradiction, Solver, grade

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
NODE = shutil.which("node")


def run_js(requests):
    text = "".join(json.dumps(r) + "\n" for r in requests)
    out = subprocess.run([NODE, os.path.join(ROOT, "tools", "engine-cli.mjs"), "batch"],
                         input=text, capture_output=True, text=True, check=True, cwd=ROOT)
    return [json.loads(line) for line in out.stdout.splitlines()]


@unittest.skipUnless(NODE, "Node.js is not installed")
class ParityTest(unittest.TestCase):
    def test_rng(self):
        (js,) = run_js([{"op": "rng", "seed": 987654321, "count": 50}])
        r = Rng(987654321)
        self.assertEqual(js["values"], [r.next_u32() for _ in range(50)])

    def test_grids(self):
        shapes = [("square", 4, 6), ("hex", 3, 4), ("cairo", 1, 1), ("cairo", 3, 4)]
        results = run_js([{"op": "grid", "kind": k, "rows": r, "cols": c} for k, r, c in shapes])
        for (kind, rows, cols), js in zip(shapes, results):
            g = make_grid(kind, rows, cols)
            self.assertEqual(js["edgeVertices"], [list(x) for x in g.edge_vertices])
            self.assertEqual(js["edgeFaces"], [list(x) for x in g.edge_faces])
            self.assertEqual(js["faceEdges"], g.face_edges)
            self.assertEqual(js["corners"], [list(x) for x in g.corners])
            self.assertEqual(js["vertexCorners"], [[list(x) for x in v] for v in g.vertex_corners])
            for (x1, y1), (x2, y2) in zip(js["coords"], g.coords):
                self.assertAlmostEqual(x1, x2)
                self.assertAlmostEqual(y1, y2)

    def test_generator_and_solver(self):
        specs = [(kind, size, level, seed)
                 for kind, size in (("square", 5), ("square", 8), ("hex", 5), ("cairo", 4))
                 for level in (1, 2, 3, 4, 5)
                 for seed in (1, 2)]
        requests = [{"op": "generate", "kind": k, "rows": n, "cols": n, "level": lv, "seed": s}
                    for k, n, lv, s in specs]
        for (kind, size, level, seed), js in zip(specs, run_js(requests)):
            with self.subTest(kind=kind, size=size, level=level, seed=seed):
                p = generate(kind, size, size, level, seed).to_dict()
                for key in ("clues", "level", "solution"):
                    self.assertEqual(js[key], p[key])

        # Same marks at every level, also for puzzles the level cannot finish.
        puzzles = [generate("square", 7, 7, 5, 3), generate("hex", 5, 5, 4, 4)]
        requests, expected = [], []
        for p in puzzles:
            clues = "".join("." if k is None else str(k) for k in p.clues)
            for level in (1, 2, 3, 4):
                requests.append({"op": "solve", "kind": p.kind, "rows": p.rows, "cols": p.cols,
                                 "clues": clues, "level": level})
                s = Solver(p.grid, p.clues, level)
                try:
                    s.propagate()
                    expected.append(("".join(map(str, s.edges)), "".join(map(str, s.shade)),
                                     ",".join(map(str, s.corner)), s.is_solved()))
                except Contradiction:
                    expected.append(None)
            requests.append({"op": "grade", "kind": p.kind, "rows": p.rows, "cols": p.cols,
                             "clues": clues})
            expected.append(grade(p.grid, p.clues))
        for want, got in zip(expected, run_js(requests)):
            if isinstance(want, tuple):
                self.assertEqual((got["edges"], got["shade"], got["corner"], got["solved"]), want)
            else:
                self.assertEqual(got["level"], want)


if __name__ == "__main__":
    unittest.main()
