"""Puzzle generation with a target difficulty.

1. Draw a random loop (:func:`loops.random_loop`); it is the hidden solution.
   Its *full clues* are the number of loop edges around every face.
2. **Reveal.** Start with no clue and run the solver of the target level.
   Whenever it gets stuck, reveal the clue of a random face that still touches
   an undecided edge, and carry on. Earlier deductions stay valid when a clue
   is added, so this costs about one solve in total.
3. **Minimise.** Hide the revealed clues one at a time, in random order, and
   keep a clue hidden only if the target level still solves the puzzle.
4. **Check the level.** The result must *need* the target level: the
   techniques of the level below must fail on it. Otherwise try a new loop.

Level 5 (very hard) starts like level 4. After step 3 every clue is needed by
the level-4 techniques, so hiding *any* further clue defeats them. The
generator then hides a few more clues (:func:`_harden`), each time checking
with a backtracking search that the solution stays unique. One successful
removal is enough: the puzzle can then only be solved with trial and error.

All randomness comes from :class:`rng.Rng`, so ``generate(..., seed=s)``
always returns the same puzzle - in Python and in the browser.
"""

from __future__ import annotations

import time

from .grids import make_grid
from .loops import clues_for, loop_edges, random_loop
from .puzzle import Puzzle
from .rng import Rng
from .solver import (HARD, UNKNOWN, VERY_EASY, VERY_HARD, Contradiction, SearchLimit,
                     Solver, grade, search, solvable)  # noqa: F401

MAX_NODES = 1500  # backtracking budget per uniqueness check
OPEN_LIMIT = 120  # level 5: max undecided edges left by level 4 after hiding a clue


def generate(kind="square", rows=7, cols=7, level=2, seed=0, max_attempts=40,
             max_nodes=MAX_NODES, stats=None):
    """Generate a puzzle with a unique solution and difficulty ``level`` (1-5).

    If no loop yields the exact level within ``max_attempts`` (it can happen
    for very hard puzzles on tiny boards), the closest puzzle found is
    returned; its ``level`` attribute always tells the true difficulty.
    ``stats``, if given, is a dict filled with attempt counts and timings.
    """
    if not VERY_EASY <= level <= VERY_HARD:
        raise ValueError("level must be between 1 and 5")
    grid = make_grid(kind, rows, cols)
    rng = Rng(seed)
    started = time.perf_counter()
    best = None
    attempts = 0
    for attempts in range(1, max_attempts + 1):
        on_loop = loop_edges(grid, random_loop(grid, rng))
        full = clues_for(grid, on_loop)
        base = min(level, HARD)
        clues = _reveal(grid, full, base, rng)
        if clues is None:
            continue
        _minimize(grid, clues, full, base, rng, max_nodes)
        if level == VERY_HARD:
            _harden(grid, clues, full, rng, max_nodes)  # if it fails: a level-4 fallback
        if level == VERY_EASY or not _solves(grid, clues, level - 1, max_nodes):
            actual = level
        else:
            actual = _grade(grid, clues, max_nodes)
        candidate = Puzzle(kind, rows, cols, clues, actual, seed,
                           [1 if x else 0 for x in on_loop], grid)
        if actual == level:
            best = candidate
            break
        if best is None or _closer(actual, best.level, level):
            best = candidate
    if stats is not None:
        stats["attempts"] = attempts
        stats["seconds"] = time.perf_counter() - started
    return best


def _closer(a, b, target):
    """Is level ``a`` a better fallback than level ``b`` for ``target``?"""
    if b is None:
        return a is not None
    if a is None:
        return False
    return (abs(a - target), -a) < (abs(b - target), -b)


def _grade(grid, clues, max_nodes):
    try:
        return grade(grid, clues, max_nodes)
    except SearchLimit:
        return None


def _unique(solver, max_nodes):
    """Starting from a propagated level-4 solver: is there exactly one solution?"""
    if solver.is_solved():
        return True
    try:
        return len(search(solver, 2, max_nodes)) == 1
    except SearchLimit:
        return False  # treated as "not proven unique"


def _solves(grid, clues, level, max_nodes):
    if level == VERY_HARD:
        solver = Solver(grid, clues, HARD)
        try:
            solver.propagate()
        except Contradiction:
            return False
        return _unique(solver, max_nodes)
    return solvable(grid, clues, level)


def _reveal(grid, full, level, rng):
    """Step 2: reveal clues until the solver of ``level`` (1-4) solves the puzzle."""
    nf = grid.num_faces
    clues = [None] * nf
    solver = Solver(grid, clues, level)
    while True:
        solver.propagate()  # never contradicts: every clue comes from a real loop
        if solver.is_solved():
            return clues
        faces = [f for f in range(nf) if clues[f] is None and
                 any(solver.edges[e] == UNKNOWN for e in grid.face_edges[f])]
        if not faces:
            return None  # even all the clues are not enough at this level
        f = rng.choice(faces)
        clues[f] = full[f]
        solver.add_clue(f, full[f])


def _harden(grid, clues, full, rng, max_nodes):
    """Level 5: hide extra clues of a minimal level-4 puzzle while the solution
    stays unique. Returns how many clues were hidden (0 = failed).

    A candidate is skipped when the level-4 techniques, without that clue,
    leave too much of the board undecided: such puzzles would need very deep
    guessing (and are slow to check). We stop after a few successful removals.
    """
    order = [f for f in range(grid.num_faces) if clues[f] is not None]
    rng.shuffle(order)
    wanted = 1 + grid.num_faces // 100
    open_limit = OPEN_LIMIT
    hidden = 0
    for f in order:
        clues[f] = None
        solver = Solver(grid, clues, HARD)
        solver.propagate()  # no contradiction: the clues come from a real loop
        if solver.edges.count(UNKNOWN) <= open_limit and _unique(solver, max_nodes):
            hidden += 1
            if hidden == wanted:
                break
        else:
            clues[f] = full[f]
    return hidden


def _minimize(grid, clues, full, level, rng, max_nodes):
    """Step 3: hide every clue that is not needed (in random order).
    Returns how many clues were hidden."""
    order = [f for f in range(grid.num_faces) if clues[f] is not None]
    rng.shuffle(order)
    hidden = 0
    for f in order:
        clues[f] = None
        if _solves(grid, clues, level, max_nodes):
            hidden += 1
        else:
            clues[f] = full[f]
    return hidden
