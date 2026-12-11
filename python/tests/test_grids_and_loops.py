import math
import unittest

from slitherlink.grids import OUTSIDE, cairo, hexagonal, make_grid, square
from slitherlink.loops import clues_for, loop_edges, random_loop
from slitherlink.rng import Rng


class RngTest(unittest.TestCase):
    def test_known_values(self):
        # Mulberry32 reference values, also checked against js/engine/rng.js.
        r = Rng(1)
        self.assertEqual([r.next_u32() for _ in range(5)],
                         [2693262067, 11749833, 2265367787, 4213581821, 4159151403])

    def test_below_stays_in_range(self):
        r = Rng(7)
        for n in (1, 2, 3, 10, 1000):
            for _ in range(200):
                self.assertTrue(0 <= r.below(n) < n)

    def test_shuffle_is_a_permutation(self):
        items = list(range(50))
        Rng(3).shuffle(items)
        self.assertEqual(sorted(items), list(range(50)))
        self.assertNotEqual(items, list(range(50)))


class GridTest(unittest.TestCase):
    def check_planar(self, g):
        # Euler's formula without the outer face: V - E + F = 1.
        self.assertEqual(g.num_vertices - g.num_edges + g.num_faces, 1)
        for e, (f, h) in enumerate(g.edge_faces):
            self.assertIn(e, g.face_edges[f])
            if h != OUTSIDE:
                self.assertIn(e, g.face_edges[h])
        for f in range(g.num_faces):
            cycle, edges = g.face_vertices[f], g.face_edges[f]
            for i, e in enumerate(edges):
                self.assertEqual(set(g.edge_vertices[e]), {cycle[i], cycle[(i + 1) % len(cycle)]})
        for c, (f, v, ea, eb) in enumerate(g.corners):
            self.assertIn(v, g.edge_vertices[ea])
            self.assertIn(v, g.edge_vertices[eb])
            self.assertIn(ea, g.face_edges[f])
            self.assertIn(eb, g.face_edges[f])

    def test_square_counts(self):
        g = square(3, 4)
        self.assertEqual((g.num_vertices, g.num_edges, g.num_faces), (20, 31, 12))
        self.assertEqual(g.num_corners, 48)
        self.check_planar(g)

    def test_square_edge_order(self):
        # The first face lists its edges top, right, bottom, left.
        g = square(2, 2)
        self.assertEqual(g.face_edges[0], [0, 1, 2, 3])
        self.assertEqual(g.face_edges[1][3], 1)  # shares its left edge with face 0

    def test_other_shapes(self):
        for g in (hexagonal(4, 5), make_grid("hex", 1, 1)):
            self.check_planar(g)
        self.assertEqual({len(e) for e in hexagonal(3, 3).face_edges}, {6})

    def test_cairo_tiling(self):
        for rows, cols in ((1, 1), (1, 4), (4, 1), (4, 3)):
            with self.subTest(rows=rows, cols=cols):
                g = cairo(rows, cols)
                self.check_planar(g)
                self.assertEqual(g.num_faces, 2 * rows * cols)
                self.assertEqual({len(edges) for edges in g.face_edges}, {5})
                for cycle in g.face_vertices:
                    cosines = []
                    for i, v in enumerate(cycle):
                        x, y = g.coords[v]
                        px, py = g.coords[cycle[i - 1]]
                        nx, ny = g.coords[cycle[(i + 1) % len(cycle)]]
                        a, b = (px - x, py - y), (nx - x, ny - y)
                        cosines.append((a[0] * b[0] + a[1] * b[1]) /
                                       (math.hypot(*a) * math.hypot(*b)))
                    # Three 120-degree angles and two right angles.
                    for actual, expected in zip(sorted(cosines), (-0.5, -0.5, -0.5, 0, 0)):
                        self.assertAlmostEqual(actual, expected)


class LoopTest(unittest.TestCase):
    def assert_single_loop(self, g, on):
        degree = [0] * g.num_vertices
        for e, used in enumerate(on):
            if used:
                for v in g.edge_vertices[e]:
                    degree[v] += 1
        self.assertTrue(all(d in (0, 2) for d in degree))
        lines = [e for e, used in enumerate(on) if used]
        self.assertTrue(lines)
        adjacency = {}
        for e in lines:
            a, b = g.edge_vertices[e]
            adjacency.setdefault(a, []).append(b)
            adjacency.setdefault(b, []).append(a)
        start = next(iter(adjacency))
        seen, stack = {start}, [start]
        while stack:
            for w in adjacency[stack.pop()]:
                if w not in seen:
                    seen.add(w)
                    stack.append(w)
        self.assertEqual(len(seen), len(adjacency))

    def test_random_loops_are_single_loops(self):
        for g in (square(6, 6), square(9, 13), hexagonal(6, 6), cairo(5, 5)):
            for seed in range(15):
                on = loop_edges(g, random_loop(g, Rng(seed)))
                self.assert_single_loop(g, on)

    def test_clues(self):
        g = square(1, 1)
        self.assertEqual(clues_for(g, [True] * 4), [4])


if __name__ == "__main__":
    unittest.main()
