"""Boards for Slitherlink, represented as planar graphs.

Vocabulary used throughout the package:

* **vertex** - a dot of the board.
* **edge**   - a segment joining two neighbouring dots. The loop is a set of edges.
* **face**   - a cell of the board. A face may carry a clue: the number of its
  edges that belong to the loop.
* **corner** - a face together with one of its vertices, i.e. the two edges of
  that face which meet at that vertex. Corners are used by the level-2 solver.

The region outside the board is not a face. Wherever a face index is expected,
``OUTSIDE`` (-1) stands for it.

A board is built from vertex coordinates plus, for every face, the cycle of its
vertices. Everything else (edges, incidences, corners) is derived by
:class:`Grid`. This is why the solver and the generator never need to know
whether the faces are squares, hexagons or octagons.

Determinism matters: edge and corner ids are assigned in a fixed order so that
the JavaScript port (``js/engine/grids.js``) produces exactly the same ids.
"""

from __future__ import annotations

import math

OUTSIDE = -1

KINDS = ("square", "hex", "octagon")


class Grid:
    """An immutable planar graph describing a board.

    Attributes (all lists are indexed by ids, which are small integers):

    ``coords[v]``          (x, y) position of vertex ``v`` (only used for drawing)
    ``edge_vertices[e]``   (a, b) the two vertices of edge ``e`` with a < b
    ``edge_faces[e]``      (f, g) faces on both sides of ``e``; ``g`` is OUTSIDE
                           for edges on the border of the board
    ``face_vertices[f]``   vertices of face ``f`` in cyclic order
    ``face_edges[f]``      edges of face ``f``; ``face_edges[f][i]`` joins
                           ``face_vertices[f][i]`` and ``face_vertices[f][i + 1]``
    ``face_neighbors[f]``  the face across each edge of ``f`` (OUTSIDE allowed)
    ``vertex_edges[v]``    edges touching vertex ``v`` (ascending ids)
    ``corners[c]``         (f, v, ea, eb): face f, its vertex v, and the two
                           edges of f that meet at v
    ``face_corners[f]``    list of (c, slot_a, slot_b) where slot_* are the
                           positions of the corner's edges inside face_edges[f]
    ``vertex_corners[v]``  list of (c, slot_a, slot_b) with slots inside
                           vertex_edges[v]
    """

    def __init__(self, kind, rows, cols, coords, face_cycles):
        self.kind = kind
        self.rows = rows
        self.cols = cols
        self.coords = [tuple(p) for p in coords]
        self.num_vertices = len(self.coords)
        self.num_faces = len(face_cycles)
        self.face_vertices = [list(cycle) for cycle in face_cycles]

        # Edges are numbered in order of first appearance while walking the faces.
        edge_ids = {}
        self.edge_vertices = []
        self.edge_faces = []
        self.face_edges = []
        for f, cycle in enumerate(self.face_vertices):
            k = len(cycle)
            ids = []
            for i in range(k):
                a, b = cycle[i], cycle[(i + 1) % k]
                key = (a, b) if a < b else (b, a)
                e = edge_ids.get(key)
                if e is None:
                    e = len(self.edge_vertices)
                    edge_ids[key] = e
                    self.edge_vertices.append(key)
                    self.edge_faces.append([f, OUTSIDE])
                elif self.edge_faces[e][1] == OUTSIDE:
                    self.edge_faces[e][1] = f
                else:
                    raise ValueError("an edge cannot belong to more than two faces")
                ids.append(e)
            self.face_edges.append(ids)
        self.num_edges = len(self.edge_vertices)
        self.edge_faces = [tuple(pair) for pair in self.edge_faces]

        self.vertex_edges = [[] for _ in range(self.num_vertices)]
        for e, (a, b) in enumerate(self.edge_vertices):
            self.vertex_edges[a].append(e)
            self.vertex_edges[b].append(e)

        self.face_neighbors = [
            [self.other_face(e, f) for e in self.face_edges[f]]
            for f in range(self.num_faces)
        ]

        # Corner i of a face sits at face_vertices[f][i], between the edge that
        # arrives at that vertex and the edge that leaves it.
        self.corners = []
        self.face_corners = [[] for _ in range(self.num_faces)]
        self.vertex_corners = [[] for _ in range(self.num_vertices)]
        for f in range(self.num_faces):
            cycle = self.face_vertices[f]
            edges = self.face_edges[f]
            k = len(cycle)
            for i in range(k):
                v = cycle[i]
                slot_a, slot_b = (i - 1) % k, i
                ea, eb = edges[slot_a], edges[slot_b]
                c = len(self.corners)
                self.corners.append((f, v, ea, eb))
                self.face_corners[f].append((c, slot_a, slot_b))
                vslots = self.vertex_edges[v]
                self.vertex_corners[v].append((c, vslots.index(ea), vslots.index(eb)))
        self.num_corners = len(self.corners)

    def other_face(self, e, f):
        """The face on the other side of edge ``e`` when looking from face ``f``."""
        a, b = self.edge_faces[e]
        return b if a == f else a

    def face_center(self, f):
        xs = [self.coords[v][0] for v in self.face_vertices[f]]
        ys = [self.coords[v][1] for v in self.face_vertices[f]]
        return sum(xs) / len(xs), sum(ys) / len(ys)

    def describe(self):
        return f"{self.kind} {self.rows}x{self.cols}"


def square(rows, cols):
    """A rows x cols board of square cells. Vertex (i, j) has id i * (cols + 1) + j."""
    if rows < 1 or cols < 1:
        raise ValueError("a board needs at least one row and one column")
    coords = [(j, i) for i in range(rows + 1) for j in range(cols + 1)]

    def vid(i, j):
        return i * (cols + 1) + j

    faces = [
        [vid(r, c), vid(r, c + 1), vid(r + 1, c + 1), vid(r + 1, c)]
        for r in range(rows)
        for c in range(cols)
    ]
    return Grid("square", rows, cols, coords, faces)


def _from_lattice(kind, rows, cols, face_points, scale):
    """Build a grid from faces given as cycles of exact integer lattice points.

    ``face_points`` holds, per face, a list of hashable exact coordinates. Equal
    coordinates are merged into a single vertex (numbered in order of first
    appearance). ``scale(point)`` turns an exact point into an (x, y) float pair.
    """
    vertex_ids = {}
    coords = []
    cycles = []
    for points in face_points:
        cycle = []
        for p in points:
            v = vertex_ids.get(p)
            if v is None:
                v = len(coords)
                vertex_ids[p] = v
                coords.append(scale(p))
            cycle.append(v)
        cycles.append(cycle)
    return Grid(kind, rows, cols, coords, cycles)


def hexagonal(rows, cols):
    """A rows x cols board of pointy-top hexagons; odd rows are shifted right.

    Exact lattice: x in units of sqrt(3)/2, y in units of 1/2 (circumradius 1).
    """
    if rows < 1 or cols < 1:
        raise ValueError("a board needs at least one row and one column")
    offsets = [(0, -2), (1, -1), (1, 1), (0, 2), (-1, 1), (-1, -1)]
    faces = []
    for r in range(rows):
        for c in range(cols):
            cx, cy = 2 * c + (r & 1) + 1, 3 * r + 2
            faces.append([(cx + dx, cy + dy) for dx, dy in offsets])
    half_root3 = math.sqrt(3) / 2
    return _from_lattice("hex", rows, cols, faces,
                         lambda p: (p[0] * half_root3, p[1] * 0.5))


def octagonal(rows, cols):
    """A rows x cols board of octagons with small squares between them (4.8.8 tiling).

    Octagons have edge length 1 and are centred on a lattice of pitch 1 + sqrt(2).
    The diamond-shaped squares sit where four octagons meet. Coordinates are kept
    exact as pairs (a, b) meaning (a + b*sqrt(2)) / 2.
    """
    if rows < 1 or cols < 1:
        raise ValueError("a board needs at least one row and one column")

    def add(p, q):
        return (p[0] + q[0], p[1] + q[1])

    # Octagon vertices relative to the centre, clockwise from the top-left one
    # (screen coordinates, y grows downwards). Units: (a, b) = (a + b*sqrt2)/2.
    one, h = (1, 0), (1, 1)  # 1/2 and (1 + sqrt2)/2
    neg = lambda p: (-p[0], -p[1])  # noqa: E731
    octagon = [
        (neg(one), neg(h)), (one, neg(h)), (h, neg(one)), (h, one),
        (one, h), (neg(one), h), (neg(h), one), (neg(h), neg(one)),
    ]
    pitch = (2, 2)  # 1 + sqrt2  ->  (2 + 2*sqrt2) / 2

    def centre(r, c):
        return ((pitch[0] * c + 2, pitch[1] * c + 2), (pitch[0] * r + 2, pitch[1] * r + 2))

    faces = []
    for r in range(rows):
        for c in range(cols):
            cx, cy = centre(r, c)
            faces.append([(add(cx, dx), add(cy, dy)) for dx, dy in octagon])
    # Diamonds between octagons (r, c), (r, c+1), (r+1, c), (r+1, c+1): squares of
    # side 1 turned by 45 degrees, so their half-diagonal is sqrt2/2 -> (0, 1).
    s = (0, 1)
    for r in range(rows - 1):
        for c in range(cols - 1):
            cx, cy = centre(r, c)
            hx, hy = add(cx, (1, 1)), add(cy, (1, 1))  # where the four octagons meet
            faces.append([
                (hx, add(hy, neg(s))), (add(hx, s), hy),
                (hx, add(hy, s)), (add(hx, neg(s)), hy),
            ])
    root2 = math.sqrt(2)
    return _from_lattice("octagon", rows, cols, faces,
                         lambda p: ((p[0][0] + p[0][1] * root2) / 2,
                                    (p[1][0] + p[1][1] * root2) / 2))


def make_grid(kind, rows, cols):
    if kind == "square":
        return square(rows, cols)
    if kind == "hex":
        return hexagonal(rows, cols)
    if kind == "octagon":
        return octagonal(rows, cols)
    raise ValueError(f"unknown grid kind {kind!r} (expected one of {KINDS})")
