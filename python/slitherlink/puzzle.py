"""Puzzles: clues on a board, plus text formats to store and display them.

A puzzle is written as a short *code*::

    square:5x5:3...2.1..0...2...3..1.22.

that is ``<kind>:<rows>x<cols>:<one character per face>`` where the character
is the clue digit, or ``.`` for a face without a clue. Faces are listed in the
order of :mod:`slitherlink.grids` (row by row for square boards). The website
uses the same format.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional

from .grids import make_grid
from .solver import CROSS, LINE, LEVEL_NAMES, UNKNOWN


def clues_to_string(clues):
    return "".join("." if k is None else str(k) for k in clues)


def clues_from_string(text):
    return [None if ch == "." else int(ch) for ch in text]


@dataclass
class Puzzle:
    kind: str
    rows: int
    cols: int
    clues: List[Optional[int]]
    level: Optional[int] = None  # difficulty, 1 (very easy) to 5 (very hard)
    seed: Optional[int] = None  # seed used by the generator, if any
    solution: Optional[List[int]] = None  # 0/1 per edge, if known
    _grid: object = field(default=None, repr=False, compare=False)

    @property
    def grid(self):
        if self._grid is None:
            self._grid = make_grid(self.kind, self.rows, self.cols)
        return self._grid

    @property
    def level_name(self):
        return LEVEL_NAMES.get(self.level, "unknown")

    def code(self):
        return f"{self.kind}:{self.rows}x{self.cols}:{clues_to_string(self.clues)}"

    @classmethod
    def from_code(cls, code):
        try:
            kind, size, text = code.strip().split(":")
            rows, cols = (int(x) for x in size.lower().split("x"))
        except ValueError:
            raise ValueError("expected a code like 'square:5x5:3...2.1..0...'") from None
        puzzle = cls(kind, rows, cols, clues_from_string(text))
        if len(puzzle.clues) != puzzle.grid.num_faces:
            raise ValueError(f"{kind} {rows}x{cols} needs {puzzle.grid.num_faces} clue "
                             f"characters, got {len(puzzle.clues)}")
        return puzzle

    def to_dict(self):
        data = {"kind": self.kind, "rows": self.rows, "cols": self.cols,
                "clues": clues_to_string(self.clues)}
        if self.level is not None:
            data["level"] = self.level
        if self.seed is not None:
            data["seed"] = self.seed
        if self.solution is not None:
            data["solution"] = "".join(str(x) for x in self.solution)
        return data

    @classmethod
    def from_dict(cls, data):
        solution = data.get("solution")
        return cls(data["kind"], data["rows"], data["cols"], clues_from_string(data["clues"]),
                   data.get("level"), data.get("seed"),
                   [int(ch) for ch in solution] if solution else None)

    def render(self, edges=None):
        """Text picture of a square board. ``edges``: solver marks or 0/1 list."""
        return render(self.grid, self.clues, edges)


def render(grid, clues, edges=None):
    """ASCII art of a square board: ``---``/``|`` lines, ``x`` crosses."""
    if grid.kind != "square":
        raise ValueError("text rendering is only available for square boards")
    rows, cols = grid.rows, grid.cols
    ids = {pair: e for e, pair in enumerate(grid.edge_vertices)}

    def state(a, b):
        if edges is None:
            return UNKNOWN
        return edges[ids[(a, b) if a < b else (b, a)]]

    def vid(i, j):
        return i * (cols + 1) + j

    out = []
    for i in range(rows + 1):
        line = ""
        for j in range(cols):
            s = state(vid(i, j), vid(i, j + 1))
            line += "+" + ("---" if s == LINE else " x " if s == CROSS else "   ")
        out.append(line + "+")
        if i == rows:
            break
        line = ""
        for j in range(cols + 1):
            s = state(vid(i, j), vid(i + 1, j))
            line += "|" if s == LINE else "x" if s == CROSS else " "
            if j < cols:
                k = clues[i * cols + j]
                line += f" {k} " if k is not None else "   "
        out.append(line)
    return "\n".join(out)
