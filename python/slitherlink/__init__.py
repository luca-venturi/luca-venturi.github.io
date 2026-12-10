"""Slitherlink: boards, a graded solver and a puzzle generator.

Quick tour::

    from slitherlink import generate, grade, Puzzle

    p = generate("square", 7, 7, level=3, seed=42)
    print(p.render())            # the puzzle
    print(p.render(p.solution))  # its solution
    print(p.code())              # 'square:7x7:...'
    grade(p.grid, p.clues)       # -> 3

Modules: grids (boards), loops (random loops), solver (techniques and grading),
generator (puzzles of a given difficulty), puzzle (formats), rng (deterministic
random numbers shared with the JavaScript port), cli (command line).
"""

from .generator import generate
from .grids import hexagonal, make_grid, octagonal, square
from .puzzle import Puzzle, render
from .solver import (CROSS, EASY, HARD, LEVEL_NAMES, LINE, MEDIUM, UNKNOWN, VERY_EASY,
                     VERY_HARD, Contradiction, SearchLimit, Solver, grade, search, solvable)

__all__ = [
    "generate", "grade", "search", "solvable", "Solver", "Puzzle", "render",
    "make_grid", "square", "hexagonal", "octagonal", "Contradiction", "SearchLimit",
    "UNKNOWN", "LINE", "CROSS", "VERY_EASY", "EASY", "MEDIUM", "HARD", "VERY_HARD",
    "LEVEL_NAMES",
]
