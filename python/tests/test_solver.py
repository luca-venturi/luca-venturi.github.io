import hashlib
import os
import re
import unittest

from brute import count_solutions
from slitherlink import Puzzle
from slitherlink.generator import generate
from slitherlink.grids import square
from slitherlink.solver import (CROSS, EASY, HARD, LINE, MEDIUM, SMALL_LOOP, UNKNOWN, VERY_EASY,
                                VERY_HARD, Contradiction, Solver, grade, search, solvable)

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))

# What the generator makes from a few fixed seeds, for each STORE_VERSION of
# js/generator-client.js (see test_generator_fingerprint).
GENERATOR_FINGERPRINTS = {1: "0a8b0132706bf936", 2: "d9a19cb60ed7b5bd"}


def solve_marks(code, level):
    p = Puzzle.from_code(code)
    s = Solver(p.grid, p.clues, level)
    s.propagate()
    return p, s


class BasicRulesTest(unittest.TestCase):
    def test_zero_crosses_its_edges(self):
        _, s = solve_marks("square:3x3:....0....", VERY_EASY)
        for e in s.grid.face_edges[4]:
            self.assertEqual(s.edges[e], CROSS)

    def test_three_in_a_corner_needs_corners(self):
        # Counting alone cannot place anything around a lone 3 in a corner...
        _, s1 = solve_marks("square:3x3:3........", VERY_EASY)
        self.assertEqual(s1.edges[0], UNKNOWN)
        # ...but corner reasoning draws its two outer edges.
        _, s2 = solve_marks("square:3x3:3........", EASY)
        top, left = 0, 3
        self.assertEqual((s2.edges[top], s2.edges[left]), (LINE, LINE))

    def test_one_in_a_corner(self):
        _, s = solve_marks("square:3x3:1........", EASY)
        self.assertEqual((s.edges[0], s.edges[3]), (CROSS, CROSS))

    def test_dot_rule(self):
        g = square(2, 2)
        s = Solver(g, [None] * 4, VERY_EASY)
        s.assume(0, LINE)  # top edge of face 0, ends at the top-left corner dot
        s.propagate()
        self.assertEqual(s.edges[3], LINE)  # the corner dot has only one other edge

    def test_no_premature_loop(self):
        # A 1x1 loop around the middle cell while another line exists elsewhere.
        g = square(3, 3)
        clues = [None] * 9
        s = Solver(g, clues, EASY)
        middle = g.face_edges[4]
        for e in middle[:3]:
            s.assume(e, LINE)
        s.assume(g.face_edges[0][0], LINE)  # an unrelated line
        s.propagate()
        self.assertEqual(s.edges[middle[3]], CROSS)

    def test_long_loops_wait_for_hard(self):
        # A path around a rows x cols block of cells, missing one edge, plus an
        # unrelated line on the border: closing the path is never the solution.
        def closing_edge(rows, cols, level):
            g = square(rows + 2, cols + 2)
            width = cols + 2
            inner = lambda f: f >= 0 and 1 <= f // width <= rows and 1 <= f % width <= cols
            path = [e for e in range(g.num_edges) if sum(map(inner, g.edge_faces[e])) == 1]
            s = Solver(g, [None] * g.num_faces, level)
            for e in path[1:]:
                s.assume(e, LINE)
            bottom_cell = (rows + 1) * width + 2
            s.assume(next(e for e in g.face_edges[bottom_cell] if -1 in g.edge_faces[e]), LINE)
            s.propagate()
            return len(path), s.edges[path[0]]

        self.assertEqual(SMALL_LOOP, 12)
        self.assertEqual(closing_edge(3, 3, VERY_EASY), (12, UNKNOWN))
        self.assertEqual(closing_edge(3, 3, EASY), (12, CROSS))      # 12 edges: small
        self.assertEqual(closing_edge(3, 4, MEDIUM), (14, UNKNOWN))  # 14 edges: too long
        self.assertEqual(closing_edge(3, 4, HARD), (14, CROSS))

    def test_loop_links_in_chains(self):
        # A path runs under the top dot (0, 2), from (0, 1) to (0, 3). The dot's
        # third edge is crossed, so its two other edges are both lines or both
        # crossed. Both lines would close a small loop without the line in the
        # middle of the board: only the loop link of the chains sees it.
        g = square(5, 5)
        ids = {tuple(sorted(vs)): e for e, vs in enumerate(g.edge_vertices)}
        dot = lambda i, j: i * 6 + j  # noqa: E731
        h = lambda i, j: ids[(dot(i, j), dot(i, j + 1))]  # noqa: E731
        v = lambda i, j: ids[(dot(i, j), dot(i + 1, j))]  # noqa: E731
        lines = [v(0, 1), h(1, 1), h(1, 2), v(0, 3), v(3, 3)]

        def top_edges(with_links):
            s = Solver(g, [None] * 25, HARD)
            if not with_links:
                s._loop_clauses = lambda either: None
            for e in lines:
                s.assume(e, LINE)
            s.propagate()
            return s.edges[h(0, 1)], s.edges[h(0, 2)]

        self.assertEqual(top_edges(False), (UNKNOWN, UNKNOWN))
        self.assertEqual(top_edges(True), (CROSS, CROSS))

    def test_contradiction(self):
        p = Puzzle.from_code("square:2x2:4444")
        with self.assertRaises(Contradiction):
            Solver(p.grid, p.clues, VERY_EASY).propagate()
        self.assertIsNone(grade(p.grid, p.clues))

    def test_ambiguous_puzzle_is_not_graded(self):
        p = Puzzle.from_code("square:3x3:.........")
        self.assertIsNone(grade(p.grid, p.clues))
        self.assertEqual(len(search(Solver(p.grid, p.clues), 2)), 2)


class GeneratedPuzzlesTest(unittest.TestCase):
    """Generated puzzles: unique (checked by an independent brute force),
    solved by their level, and not by the level below."""

    def test_levels_on_small_boards(self):
        for level in (VERY_EASY, EASY, MEDIUM, HARD, VERY_HARD):
            for seed in range(3):
                with self.subTest(level=level, seed=seed):
                    p = generate("square", 5, 5, level, seed)
                    self.assertEqual(p.level, level)
                    solutions = count_solutions(p.grid, p.clues, 2)
                    self.assertEqual(solutions, [p.solution])
                    self.assertEqual(grade(p.grid, p.clues), level)
                    if level <= HARD:
                        self.assertTrue(solvable(p.grid, p.clues, level))
                    if level > VERY_EASY:
                        self.assertFalse(solvable(p.grid, p.clues, min(level - 1, HARD)))

    def test_solver_finds_the_hidden_loop(self):
        for level in (EASY, MEDIUM, HARD):
            p = generate("square", 8, 8, level, 5)
            s = Solver(p.grid, p.clues, level).propagate()
            self.assertTrue(s.is_solved())
            self.assertEqual(s.solution(), p.solution)

    def test_levels_are_monotone(self):
        # A puzzle solved at some level is solved at every higher level.
        for level in (VERY_EASY, EASY, MEDIUM):
            p = generate("square", 7, 7, level, 9)
            for higher in range(level, HARD + 1):
                self.assertTrue(solvable(p.grid, p.clues, higher))

    def test_generator_fingerprint(self):
        # Browsers keep a stock of generated puzzles. When the generator's output
        # changes, STORE_VERSION in js/generator-client.js must be bumped so that
        # they drop puzzles made by the old one (the dailies would differ between
        # players). This test fails until it is bumped and the new fingerprint
        # is added to GENERATOR_FINGERPRINTS.
        specs = [("square", 5, level, 1) for level in range(1, 6)]
        specs += [("hex", 4, 2, 1), ("hex", 4, 4, 1), ("cairo", 4, 3, 1), ("cairo", 4, 5, 1)]
        codes = "\n".join(generate(k, n, n, lv, s).code() for k, n, lv, s in specs)
        fingerprint = hashlib.sha256(codes.encode()).hexdigest()[:16]
        with open(os.path.join(ROOT, "js", "generator-client.js")) as f:
            version = int(re.search(r"STORE_VERSION = (\d+);", f.read()).group(1))
        self.assertEqual(GENERATOR_FINGERPRINTS.get(version), fingerprint,
                         f"The generator's output changed (fingerprint {fingerprint}): bump "
                         f"STORE_VERSION in js/generator-client.js (now {version}) and add "
                         "the new fingerprint to GENERATOR_FINGERPRINTS in this file.")

    def test_same_seed_same_puzzle(self):
        a = generate("square", 6, 6, MEDIUM, 123)
        b = generate("square", 6, 6, MEDIUM, 123)
        self.assertEqual(a.code(), b.code())

    def test_other_shapes(self):
        for kind in ("hex", "cairo"):
            for level in (EASY, HARD):
                with self.subTest(kind=kind, level=level):
                    p = generate(kind, 4, 4, level, 2)
                    self.assertEqual(count_solutions(p.grid, p.clues, 2), [p.solution])
                    self.assertEqual(grade(p.grid, p.clues), p.level)


class PuzzleFormatTest(unittest.TestCase):
    def test_round_trip(self):
        p = generate("square", 5, 5, EASY, 1)
        q = Puzzle.from_code(p.code())
        self.assertEqual(q.clues, p.clues)
        r = Puzzle.from_dict(p.to_dict())
        self.assertEqual((r.clues, r.level, r.solution), (p.clues, p.level, p.solution))

    def test_render(self):
        p = Puzzle.from_code("square:2x2:3...")
        self.assertEqual(p.render().splitlines()[1], "  3      ")


if __name__ == "__main__":
    unittest.main()
