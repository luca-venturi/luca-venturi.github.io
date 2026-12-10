"""Slitherlink solver with graded techniques.

The solver keeps three kinds of marks:

* ``edges[e]``  UNKNOWN, LINE (on the loop) or CROSS (not on the loop);
* ``corner[c]`` which numbers of lines (0, 1 or 2) are still possible on the two
  edges of corner ``c`` (bit n set = "n lines" still possible), level >= 2;
* ``shade[f]``  UNKNOWN, IN or OUT: is face ``f`` inside the loop? level >= 3.

Techniques are grouped in levels. A solver created with ``level=L`` applies
every technique of level <= L until nothing changes any more. The difficulty
of a puzzle is the smallest level that solves it (see :func:`grade`).

====  ==========  ============================================================
 1    very easy   Counting, one clue or one dot at a time.
 2    easy        Corners: what the two edges meeting at a dot can be, passed
                  between a clue and a dot; and no premature small loops (at
                  most SMALL_LOOP edges).
 3    medium      Inside / outside shading of the faces.
 4    hard        Chains of implications mixing lines, shading and loop
                  closure (of any length), and global loop reasoning (no
                  premature loop of any length, connectivity of the loop and
                  of both regions).
 5    very hard   Trial and error: backtracking search (:func:`search`).
====  ==========  ============================================================

Every deduction is *sound*: it holds in every solution. Hence, when the marks
end up describing one closed loop that satisfies every clue, the puzzle has
exactly one solution and the solver has found it.

The order in which techniques are applied does not change the final result
(all rules are monotone), it only changes the speed. ``js/engine/solver.js`` is
a line-by-line port of this file.
"""

from .grids import OUTSIDE

UNKNOWN, LINE, CROSS = 0, 1, 2
IN, OUT = 1, 2  # face shading; the area beyond the border is always OUT
ANY = 0b111  # corner mask: 0, 1 or 2 lines all still possible

VERY_EASY, EASY, MEDIUM, HARD, VERY_HARD = 1, 2, 3, 4, 5
LEVEL_NAMES = {1: "very easy", 2: "easy", 3: "medium", 4: "hard", 5: "very hard"}
SMALL_LOOP = 12  # levels 2-3 only stop loops of at most this many edges from closing

_POPCOUNT = [bin(i).count("1") for i in range(256)]
_DOT_TOTALS = (1 << 0) | (1 << 2)  # a dot has either 0 or 2 lines


class Contradiction(Exception):
    """The marks cannot be completed into a valid solution."""


class SearchLimit(Exception):
    """The backtracking search gave up after visiting too many positions."""


class _Queue:
    """Ids (of faces, dots or edges) waiting to be examined; each id at most once."""

    __slots__ = ("items", "queued")

    def __init__(self, size):
        self.items = []
        self.queued = bytearray(size)

    def push(self, i):
        if not self.queued[i]:
            self.queued[i] = 1
            self.items.append(i)

    def pop(self):
        i = self.items.pop()
        self.queued[i] = 0
        return i

    def copy(self):
        other = _Queue.__new__(_Queue)
        other.items = self.items[:]
        other.queued = bytearray(self.queued)
        return other


class Solver:
    """Deduces marks for one puzzle using the techniques of levels 1..``level``."""

    def __init__(self, grid, clues, level=HARD):
        if not VERY_EASY <= level <= HARD:
            raise ValueError("solver levels are 1-4 (level 5 is search())")
        self.grid = grid
        self.level = level
        self.clues = list(clues)
        self.edges = [UNKNOWN] * grid.num_edges
        self.corner = [ANY] * grid.num_corners
        self.shade = [UNKNOWN] * grid.num_faces
        self.deductions = [0] * (HARD + 1)  # marks found, by level (0 = assumed)
        self.changes = 0  # any mark changed (edges, corners or shading)
        self.use_chains = True  # search() turns the (costly) chains off

        nf, nv, ne = grid.num_faces, grid.num_vertices, grid.num_edges
        self._count_faces = _Queue(nf)  # level 1
        self._count_dots = _Queue(nv)  # level 1
        self._corner_faces = _Queue(nf)  # level 2
        self._corner_dots = _Queue(nv)  # level 2
        self._shade_edges = _Queue(ne)  # level 3
        self._shade_faces = _Queue(nf)  # level 3
        for f, k in enumerate(self.clues):
            if k is not None:
                self._wake_clue(f)
        for v in range(nv):
            self._count_dots.push(v)
            if level >= EASY:
                self._corner_dots.push(v)
        if level >= MEDIUM:
            for e in range(ne):
                self._shade_edges.push(e)

    # ------------------------------------------------------------------ marks

    def copy(self):
        other = Solver.__new__(Solver)
        other.grid = self.grid
        other.level = self.level
        other.clues = self.clues[:]
        other.edges = self.edges[:]
        other.corner = self.corner[:]
        other.shade = self.shade[:]
        other.deductions = self.deductions[:]
        other.changes = self.changes
        other.use_chains = self.use_chains
        for name in ("_count_faces", "_count_dots", "_corner_faces",
                     "_corner_dots", "_shade_edges", "_shade_faces"):
            setattr(other, name, getattr(self, name).copy())
        return other

    def add_clue(self, f, k):
        """Reveal one more clue (used by the generator). Earlier deductions stay valid."""
        self.clues[f] = k
        self._wake_clue(f)
        if self.level >= EASY:
            for v in self.grid.face_vertices[f]:
                self._corner_dots.push(v)

    def assume(self, e, value):
        """Set an edge from outside (a guess during search, or a player's mark)."""
        self._set_edge(e, value, 0)

    def _wake_clue(self, f):
        self._count_faces.push(f)
        if self.level >= EASY:
            self._corner_faces.push(f)
        if self.level >= MEDIUM:
            self._shade_faces.push(f)

    def _set_edge(self, e, value, level):
        old = self.edges[e]
        if old == value:
            return
        if old != UNKNOWN:
            raise Contradiction
        self.edges[e] = value
        self.deductions[level] += 1
        self.changes += 1
        g, clues, lv = self.grid, self.clues, self.level
        for f in g.edge_faces[e]:
            if f != OUTSIDE and clues[f] is not None:
                self._count_faces.push(f)
                if lv >= EASY:
                    self._corner_faces.push(f)
        for v in g.edge_vertices[e]:
            self._count_dots.push(v)
            if lv >= EASY:
                self._corner_dots.push(v)
        if lv >= MEDIUM:
            self._shade_edges.push(e)

    def _set_shade(self, f, value, level):
        old = self.shade[f]
        if old == value:
            return
        if old != UNKNOWN:
            raise Contradiction
        self.shade[f] = value
        self.deductions[level] += 1
        self.changes += 1
        g, clues = self.grid, self.clues
        for e in g.face_edges[f]:
            self._shade_edges.push(e)
        if clues[f] is not None:
            self._shade_faces.push(f)
        for h in g.face_neighbors[f]:
            if h != OUTSIDE and clues[h] is not None:
                self._shade_faces.push(h)

    def _narrow_corner(self, c, allowed):
        old = self.corner[c]
        new = old & allowed
        if new == old:
            return
        if not new:
            raise Contradiction
        self.corner[c] = new
        self.changes += 1
        f, v, _, _ = self.grid.corners[c]
        if self.clues[f] is not None:
            self._corner_faces.push(f)
        self._corner_dots.push(v)

    # ------------------------------------------------------------- main loop

    def propagate(self):
        """Apply all allowed techniques until nothing changes.

        Raises :class:`Contradiction` if the marks turn out to be impossible.
        Returns the solver itself, for chaining.
        """
        while True:
            self._run_queues()
            if self.level >= EASY and self._no_premature_loops():
                continue
            if self.level >= HARD and (self._global_rules() or
                                       (self.use_chains and self._chains())):
                continue
            return self

    def _run_queues(self):
        """Local techniques (levels 1-3) only look at what changed recently."""
        q1f, q1v = self._count_faces, self._count_dots
        q2f, q2v = self._corner_faces, self._corner_dots
        q3e, q3f = self._shade_edges, self._shade_faces
        while True:
            if q1f.items:
                self._count_face(q1f.pop())
            elif q1v.items:
                self._count_dot(q1v.pop())
            elif q2v.items:
                self._corner_dot(q2v.pop())
            elif q2f.items:
                self._corner_face(q2f.pop())
            elif q3e.items:
                self._shade_edge(q3e.pop())
            elif q3f.items:
                self._shade_face(q3f.pop())
            else:
                return

    # ------------------------------------------------- level 1: counting

    def _count_face(self, f):
        """Level 1 - a clue k:
        * already has k lines        -> its other edges are crosses;
        * has exactly k edges left that are lines or undecided -> they are lines.
        """
        k = self.clues[f]
        edges = self.edges
        lines = unknown = 0
        for e in self.grid.face_edges[f]:
            s = edges[e]
            if s == LINE:
                lines += 1
            elif s == UNKNOWN:
                unknown += 1
        if lines > k or lines + unknown < k:
            raise Contradiction
        if not unknown:
            return
        if lines == k:
            fill = CROSS
        elif lines + unknown == k:
            fill = LINE
        else:
            return
        for e in self.grid.face_edges[f]:
            if edges[e] == UNKNOWN:
                self._set_edge(e, fill, VERY_EASY)

    def _count_dot(self, v):
        """Level 1 - the loop visits a dot at most once, so a dot has 0 or 2 lines:
        * two lines                        -> its other edges are crosses;
        * one line and one undecided edge  -> that edge is a line;
        * no line and one undecided edge   -> that edge is a cross (dead end).
        """
        edges = self.edges
        lines = unknown = 0
        for e in self.grid.vertex_edges[v]:
            s = edges[e]
            if s == LINE:
                lines += 1
            elif s == UNKNOWN:
                unknown += 1
        if lines > 2 or (lines == 1 and unknown == 0):
            raise Contradiction
        if not unknown:
            return
        if lines == 2:
            fill = CROSS
        elif unknown == 1:
            fill = LINE if lines == 1 else CROSS
        else:
            return
        for e in self.grid.vertex_edges[v]:
            if edges[e] == UNKNOWN:
                self._set_edge(e, fill, VERY_EASY)

    # ------------------------------------------------- level 2: corners, loops

    def _corner_dot(self, v):
        corners = [item for item in self.grid.vertex_corners[v]
                   if self.clues[self.grid.corners[item[0]][0]] is not None]
        self._complete(self.grid.vertex_edges[v], corners, _DOT_TOTALS)

    def _corner_face(self, f):
        self._complete(self.grid.face_edges[f], self.grid.face_corners[f],
                       1 << self.clues[f])

    def _completions(self, edge_ids, corners, totals):
        """All ways to decide the undecided edges among ``edge_ids`` so that the
        number of lines is allowed by ``totals`` (a bitmask) and every corner in
        ``corners`` keeps an allowed number of lines.

        Returns (free_slots, completions); each completion is a bitmask over
        positions in ``edge_ids`` (bit set = line).
        """
        edges, corner = self.edges, self.corner
        known = 0
        free = []
        for slot, e in enumerate(edge_ids):
            s = edges[e]
            if s == LINE:
                known |= 1 << slot
            elif s == UNKNOWN:
                free.append(slot)
        n = len(free)
        result = []
        for bits in range(1 << n):
            full = known
            for i in range(n):
                if bits >> i & 1:
                    full |= 1 << free[i]
            if not totals >> _POPCOUNT[full] & 1:
                continue
            for c, sa, sb in corners:
                if not corner[c] >> ((full >> sa & 1) + (full >> sb & 1)) & 1:
                    break
            else:
                result.append(full)
        return free, result

    def _complete(self, edge_ids, corners, totals):
        """Level 2 - corners. Try every completion of one clue (or one dot) that
        respects its count and what is known about its corners. Then:
        * an edge with the same value in every completion is decided;
        * every corner learns how many lines it can still have.

        Corner knowledge flows between a clue and the dots around it. This
        covers the classic patterns: 3, 1 or 2 in a corner of the board, a line
        entering a 3 or a 1 at a corner, diagonal 3s, lines propagating along
        diagonals of 2s, ... (0 next to 3 is plain counting, level 1)
        """
        free, completions = self._completions(edge_ids, corners, totals)
        if not completions:
            raise Contradiction
        seen_line = 0
        seen_cross = 0
        seen_corner = [0] * len(corners)
        for full in completions:
            seen_line |= full
            seen_cross |= ~full
            for j, (c, sa, sb) in enumerate(corners):
                seen_corner[j] |= 1 << ((full >> sa & 1) + (full >> sb & 1))
        for slot in free:
            if not seen_line >> slot & 1:
                self._set_edge(edge_ids[slot], CROSS, EASY)
            elif not seen_cross >> slot & 1:
                self._set_edge(edge_ids[slot], LINE, EASY)
        for j, (c, _, _) in enumerate(corners):
            self._narrow_corner(c, seen_corner[j])

    def _no_premature_loops(self):
        """Level 2 - an undecided edge joining the two ends of the same path
        would close a loop. That is only allowed if this loop contains every
        line and satisfies every clue (it would be the solution); otherwise the
        edge is a cross.

        Levels 2 and 3 only look at small loops, at most SMALL_LOOP edges
        counting the closing one, which a player sees at a glance. Level 4
        checks loops of any length: finding the two ends of a long path means
        tracking the loop across the whole board.
        """
        g, edges = self.grid, self.edges
        parent = list(range(g.num_vertices))

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        total = 0
        for e in range(g.num_edges):
            if edges[e] == LINE:
                a, b = g.edge_vertices[e]
                ra, rb = find(a), find(b)
                if ra != rb:
                    parent[ra] = rb
                total += 1
        if not total:
            return False
        size = [0] * g.num_vertices
        for e in range(g.num_edges):
            if edges[e] == LINE:
                size[find(g.edge_vertices[e][0])] += 1
        progress = False
        for e in range(g.num_edges):
            if edges[e] != UNKNOWN:
                continue
            a, b = g.edge_vertices[e]
            root = find(a)
            if root != find(b):
                continue
            small = size[root] + 1 <= SMALL_LOOP
            if not small and self.level < HARD:
                continue
            if size[root] == total and self._closing_solves(e):
                continue
            self._set_edge(e, CROSS, EASY if small else HARD)
            progress = True
        return progress

    def _closing_solves(self, *extra):
        """Would drawing the edges ``extra`` satisfy every clue (given the current lines)?"""
        g, edges = self.grid, self.edges
        for f, k in enumerate(self.clues):
            if k is None:
                continue
            n = 0
            for x in g.face_edges[f]:
                if x in extra or edges[x] == LINE:
                    n += 1
            if n != k:
                return False
        return True

    # ------------------------------------------------- level 3: shading

    def _shade_edge(self, e):
        """Level 3 - faces on both sides of a line have different shades; faces
        on both sides of a cross have the same shade. Beyond the border is
        outside. Works in both directions (two shaded faces decide their edge).
        """
        f, h = self.grid.edge_faces[e]
        sf = self.shade[f]
        sh = OUT if h == OUTSIDE else self.shade[h]
        s = self.edges[e]
        if s == UNKNOWN:
            if sf and sh:
                self._set_edge(e, LINE if sf != sh else CROSS, MEDIUM)
            return
        if sf and sh:
            if (sf != sh) != (s == LINE):
                raise Contradiction
        elif sf:
            self._set_shade(h, sf if s == CROSS else 3 - sf, MEDIUM)
        elif sh:
            self._set_shade(f, sh if s == CROSS else 3 - sh, MEDIUM)

    def _shade_face(self, f):
        """Level 3 - a clue k counts its neighbours with the other shade: exactly
        k of them differ from it. If too many neighbours are inside for the
        clue to be inside too, the clue is outside (and vice versa).
        """
        if self.shade[f] != UNKNOWN:
            return
        k = self.clues[f]
        n_in = n_out = 0
        neighbours = self.grid.face_neighbors[f]
        for h in neighbours:
            s = OUT if h == OUTSIDE else self.shade[h]
            if s == IN:
                n_in += 1
            elif s == OUT:
                n_out += 1
        m = len(neighbours)
        can_be_in = n_out <= k <= m - n_in  # if inside, the lines are its outside neighbours
        can_be_out = n_in <= k <= m - n_out
        if not can_be_in and not can_be_out:
            raise Contradiction
        if not can_be_in:
            self._set_shade(f, OUT, MEDIUM)
        elif not can_be_out:
            self._set_shade(f, IN, MEDIUM)

    # ------------------------------------------------- level 4: global rules

    def _global_rules(self):
        """Level 4 - reasoning about the loop as a whole. True if anything changed."""
        before = self.changes
        self._loop_connectivity()
        self._region_connectivity(IN)
        self._region_connectivity(OUT)
        return self.changes != before

    def _loop_connectivity(self):
        """The loop is a single cycle inside the graph of edges that are not crosses:
        * it never uses a bridge of that graph (an edge whose removal would cut
          the graph in two): bridges are crosses;
        * all lines lie in one connected piece; other pieces are crossed out.
        """
        g, edges = self.grid, self.edges
        nv = g.num_vertices
        disc = [-1] * nv
        low = [0] * nv
        comp = [-1] * nv
        bridges = []
        time = 0
        for root in range(nv):
            if disc[root] != -1:
                continue
            disc[root] = low[root] = time
            time += 1
            comp[root] = root
            stack = [(root, -1, 0)]
            while stack:
                v, parent_edge, i = stack[-1]
                incident = g.vertex_edges[v]
                if i < len(incident):
                    stack[-1] = (v, parent_edge, i + 1)
                    e = incident[i]
                    if e == parent_edge or edges[e] == CROSS:
                        continue
                    a, b = g.edge_vertices[e]
                    w = b if a == v else a
                    if disc[w] == -1:
                        disc[w] = low[w] = time
                        time += 1
                        comp[w] = root
                        stack.append((w, e, 0))
                    elif disc[w] < low[v]:
                        low[v] = disc[w]
                else:
                    stack.pop()
                    if stack:
                        u = stack[-1][0]
                        if low[v] < low[u]:
                            low[u] = low[v]
                        if low[v] > disc[u]:
                            bridges.append(parent_edge)
        line_piece = -1
        for e in range(g.num_edges):
            if edges[e] == LINE:
                piece = comp[g.edge_vertices[e][0]]
                if line_piece == -1:
                    line_piece = piece
                elif piece != line_piece:
                    raise Contradiction
        for e in bridges:
            self._set_edge(e, CROSS, HARD)  # raises Contradiction if e is a line
        if line_piece != -1:
            for e in range(g.num_edges):
                if edges[e] == UNKNOWN and comp[g.edge_vertices[e][0]] != line_piece:
                    self._set_edge(e, CROSS, HARD)

    def _region_connectivity(self, color):
        """The inside of the loop is one connected region; so is the outside,
        which moreover touches the border. Two faces of a region can only be
        joined through faces that may belong to it, across edges that are not
        lines. Hence:
        * a face that cannot be joined to the region does not belong to it;
        * a face (or an edge) that every connection must use belongs to it
          (articulation points and bridges of the region graph).
        """
        g, edges, shade = self.grid, self.edges, self.shade
        nf = g.num_faces
        other = 3 - color
        beyond = nf  # extra node standing for the area beyond the border (OUT)

        def usable(x):
            return color == OUT if x == beyond else shade[x] != other

        if color == OUT:
            root = beyond
        else:
            root = -1
            for f in range(nf):
                if shade[f] == IN:
                    root = f
                    break
            if root == -1:
                return  # nothing is known to be inside yet

        adjacency = [[] for _ in range(nf + 1)]
        for e in range(g.num_edges):
            if edges[e] == LINE:
                continue
            f, h = g.edge_faces[e]
            if h == OUTSIDE:
                h = beyond
            if usable(f) and usable(h):
                adjacency[f].append((e, h))
                adjacency[h].append((e, f))

        disc = [-1] * (nf + 1)
        low = [0] * (nf + 1)
        terminals = [0] * (nf + 1)  # known members of the region in each DFS subtree
        must_join = []
        must_cross = []
        disc[root] = low[root] = 0
        time = 1
        stack = [(root, -1, 0)]
        while stack:
            x, parent_edge, i = stack[-1]
            if i < len(adjacency[x]):
                stack[-1] = (x, parent_edge, i + 1)
                e, y = adjacency[x][i]
                if e == parent_edge:
                    continue
                if disc[y] == -1:
                    disc[y] = low[y] = time
                    time += 1
                    stack.append((y, e, 0))
                elif disc[y] < low[x]:
                    low[x] = disc[y]
            else:
                stack.pop()
                if x == beyond or shade[x] == color:
                    terminals[x] += 1
                if stack:
                    u = stack[-1][0]
                    terminals[u] += terminals[x]
                    if low[x] < low[u]:
                        low[u] = low[x]
                    if terminals[x]:
                        if low[x] >= disc[u] and u != root:
                            must_join.append(u)  # cut face between members
                        if low[x] > disc[u]:
                            must_join.append(x)
                            must_cross.append(parent_edge)  # cut edge between members
        for f in range(nf):
            if disc[f] == -1:
                if shade[f] == color:
                    raise Contradiction  # a member cut off from the region
                if shade[f] == UNKNOWN:
                    self._set_shade(f, other, HARD)
        for f in must_join:
            if f != beyond:
                self._set_shade(f, color, HARD)
        for e in must_cross:
            self._set_edge(e, CROSS, HARD)

    # ------------------------------------------------- level 4: chains

    def _chains(self):
        """Level 4 - chains of implications (2-SAT propagation).

        Statements are "edge e is a line" and "face f is inside" (and their
        negations). Each single clue, dot, or edge with its two faces yields
        implications "if A then B" given the current marks, and so does the
        loop: two edges that would together close it early cannot both be
        lines (:meth:`_loop_clauses`). Following them, if A leads to "not A",
        then A is false. Every link is a one-step deduction; the chain itself
        can be arbitrarily long and can mix lines, shading and loops.
        """
        g = self.grid
        ne = g.num_edges
        edges, shade = self.edges, self.shade
        implications = [[] for _ in range(2 * (ne + g.num_faces))]

        def either(a, b):  # clause "a or b"
            implications[a ^ 1].append(b)
            implications[b ^ 1].append(a)

        def same(a, b):
            either(a ^ 1, b)
            either(a, b ^ 1)

        def different(a, b):
            either(a, b)
            either(a ^ 1, b ^ 1)

        # Literals: 2x means "variable x is true", 2x + 1 "variable x is false".
        # Variable e (< ne) is "edge e is a line"; variable ne + f is "face f is inside".
        for v in range(g.num_vertices):
            corners = [item for item in g.vertex_corners[v]
                       if self.clues[g.corners[item[0]][0]] is not None]
            self._pair_clauses(g.vertex_edges[v], corners, _DOT_TOTALS, either)
        for f, k in enumerate(self.clues):
            if k is not None:
                self._pair_clauses(g.face_edges[f], g.face_corners[f], 1 << k, either)
        for e in range(ne):
            f, h = g.edge_faces[e]
            s = edges[e]
            sf = shade[f]
            sh = OUT if h == OUTSIDE else shade[h]
            # line(e) = inside(f) xor inside(h): with one of the three known,
            # the other two are equal or opposite.
            if s == UNKNOWN:
                if sf == UNKNOWN and sh != UNKNOWN:
                    (same if sh == OUT else different)(2 * e, 2 * (ne + f))
                elif sh == UNKNOWN and sf != UNKNOWN:
                    (same if sf == OUT else different)(2 * e, 2 * (ne + h))
            elif sf == UNKNOWN and sh == UNKNOWN:
                (same if s == CROSS else different)(2 * (ne + f), 2 * (ne + h))
        self._loop_clauses(either)

        comp, count = _strongly_connected(implications)
        members = [[] for _ in range(count)]
        for lit, c in enumerate(comp):
            members[c].append(lit)
        # Tarjan numbers components so that implications only go to lower numbers.
        reach = [0] * count
        for c in range(count):
            r = 1 << c
            for lit in members[c]:
                for nxt in implications[lit]:
                    d = comp[nxt]
                    if d != c:
                        r |= reach[d]
            reach[c] = r

        found = []
        for x in range(ne + g.num_faces):
            if (edges[x] if x < ne else shade[x - ne]) != UNKNOWN:
                continue
            ct, cf = comp[2 * x], comp[2 * x + 1]
            if ct == cf:
                raise Contradiction
            if reach[ct] >> cf & 1:
                found.append((x, False))
            elif reach[cf] >> ct & 1:
                found.append((x, True))
        for x, value in found:
            if x < ne:
                self._set_edge(x, LINE if value else CROSS, HARD)
            else:
                self._set_shade(x - ne, IN if value else OUT, HARD)
        return bool(found)

    def _pair_clauses(self, edge_ids, corners, totals, either):
        """For each pair of undecided edges of one clue/dot, every combination
        of values that no completion allows becomes a clause."""
        free, completions = self._completions(edge_ids, corners, totals)
        if not completions:
            raise Contradiction
        n = len(free)
        for i in range(n):
            si = free[i]
            for j in range(i + 1, n):
                sj = free[j]
                seen = 0
                for full in completions:
                    seen |= 1 << ((full >> si & 1) * 2 + (full >> sj & 1))
                if seen == 0b1111:
                    continue
                ei, ej = edge_ids[si], edge_ids[sj]
                for bi in (0, 1):
                    for bj in (0, 1):
                        if not seen >> (bi * 2 + bj) & 1:
                            # not (ei == bi and ej == bj)
                            either(2 * ei + bi, 2 * ej + bj)

    def _loop_clauses(self, either):
        """Loop links for the chains: two undecided edges that would together
        close a loop cannot both be lines, unless that loop would be the
        solution (it holds every line and satisfies every clue).

        Two edges close a loop together exactly when both join the same two
        pieces of the current lines (a piece is a path, or a dot with no line).
        An edge that closes a loop on its own is left to the early-loop rule.
        """
        g, edges = self.grid, self.edges
        parent = list(range(g.num_vertices))

        def find(x):
            while parent[x] != x:
                parent[x] = parent[parent[x]]
                x = parent[x]
            return x

        total = 0
        for e in range(g.num_edges):
            if edges[e] == LINE:
                a, b = g.edge_vertices[e]
                ra, rb = find(a), find(b)
                if ra != rb:
                    parent[ra] = rb
                total += 1
        size = [0] * g.num_vertices  # lines in each piece
        for e in range(g.num_edges):
            if edges[e] == LINE:
                size[find(g.edge_vertices[e][0])] += 1
        groups = {}  # (piece, piece) -> the undecided edges joining them
        for e in range(g.num_edges):
            if edges[e] != UNKNOWN:
                continue
            a, b = g.edge_vertices[e]
            ra, rb = find(a), find(b)
            if ra != rb:
                groups.setdefault((min(ra, rb), max(ra, rb)), []).append(e)
        for (ra, rb), group in groups.items():
            whole = size[ra] + size[rb] == total
            for i in range(len(group)):
                for j in range(i + 1, len(group)):
                    x, y = group[i], group[j]
                    if not (whole and self._closing_solves(x, y)):
                        either(2 * x + 1, 2 * y + 1)

    # ------------------------------------------------------------- results

    def is_solved(self):
        """True when the lines form one closed loop satisfying every clue."""
        g, edges = self.grid, self.edges
        for f, k in enumerate(self.clues):
            if k is not None and sum(1 for e in g.face_edges[f] if edges[e] == LINE) != k:
                return False
        start, total = -1, 0
        for e in range(g.num_edges):
            if edges[e] == LINE:
                total += 1
                if start < 0:
                    start = e
        if not total:
            return False
        for v in range(g.num_vertices):
            if sum(1 for e in g.vertex_edges[v] if edges[e] == LINE) not in (0, 2):
                return False
        # Walk along the loop from ``start`` and count its edges.
        length, e, v = 0, start, g.edge_vertices[start][0]
        while True:
            length += 1
            a, b = g.edge_vertices[e]
            v = b if a == v else a
            nxt = next(x for x in g.vertex_edges[v] if x != e and edges[x] == LINE)
            if nxt == start:
                break
            e = nxt
        return length == total

    def solution(self):
        """The loop as a list of 0/1 per edge (undecided edges count as crosses)."""
        return [1 if s == LINE else 0 for s in self.edges]

    def branch_edge(self):
        """An undecided edge to guess, or -1. Prefers continuing a path at a dot
        where it has the fewest ways to go."""
        g, edges = self.grid, self.edges
        best, best_free = -1, 99
        for v in range(g.num_vertices):
            lines = free = 0
            first = -1
            for e in g.vertex_edges[v]:
                s = edges[e]
                if s == LINE:
                    lines += 1
                elif s == UNKNOWN:
                    free += 1
                    if first < 0:
                        first = e
            if lines == 1 and free and free < best_free:
                best, best_free = first, free
                if free == 2:
                    break
        if best >= 0:
            return best
        for e in range(g.num_edges):
            if edges[e] == UNKNOWN:
                return e
        return -1


def _strongly_connected(graph):
    """Tarjan's algorithm (iterative). Returns (component of each node, count).

    Components are numbered in reverse topological order: an arc u -> v between
    different components always satisfies comp[v] < comp[u].
    """
    n = len(graph)
    index = [-1] * n
    low = [0] * n
    on_stack = bytearray(n)
    comp = [-1] * n
    stack = []
    counter = 0
    count = 0
    for start in range(n):
        if index[start] != -1:
            continue
        index[start] = low[start] = counter
        counter += 1
        stack.append(start)
        on_stack[start] = 1
        work = [(start, 0)]
        while work:
            v, i = work[-1]
            arcs = graph[v]
            if i < len(arcs):
                work[-1] = (v, i + 1)
                w = arcs[i]
                if index[w] == -1:
                    index[w] = low[w] = counter
                    counter += 1
                    stack.append(w)
                    on_stack[w] = 1
                    work.append((w, 0))
                elif on_stack[w] and index[w] < low[v]:
                    low[v] = index[w]
            else:
                work.pop()
                if work:
                    u = work[-1][0]
                    if low[v] < low[u]:
                        low[u] = low[v]
                if low[v] == index[v]:
                    while True:
                        w = stack.pop()
                        on_stack[w] = 0
                        comp[w] = count
                        if w == v:
                            break
                    count += 1
    return comp, count


def search(solver, limit=2, max_nodes=20000):
    """Level 5 - trial and error. Depth-first search over guesses, propagating
    with ``solver``'s techniques after each guess. Returns up to ``limit``
    solutions (lists of 0/1 per edge). Raises :class:`SearchLimit` after
    ``max_nodes`` positions.

    Inside the search the chains are switched off: guessing makes up for them
    and each position is about twice as fast to propagate. This only affects
    speed, never the result.
    """
    solutions = []
    nodes = 0
    root = solver.copy()
    root.use_chains = False
    stack = [root]
    while stack:
        state = stack.pop()
        nodes += 1
        if nodes > max_nodes:
            raise SearchLimit
        try:
            state.propagate()
        except Contradiction:
            continue
        if state.is_solved():
            solutions.append(state.solution())
            if len(solutions) >= limit:
                break
            continue
        e = state.branch_edge()
        if e < 0:
            continue
        other = state.copy()
        other.assume(e, CROSS)
        stack.append(other)
        state.assume(e, LINE)
        stack.append(state)  # explored first
    return solutions


def solvable(grid, clues, level):
    """Can the techniques of ``level`` (1-4) solve the puzzle on their own?"""
    s = Solver(grid, clues, level)
    try:
        s.propagate()
    except Contradiction:
        return False
    return s.is_solved()


def grade(grid, clues, max_nodes=20000):
    """Difficulty of a puzzle: the smallest level (1-4) whose techniques solve
    it, 5 if backtracking is needed, or None if it does not have exactly one
    solution. May raise SearchLimit for huge, very ambiguous puzzles."""
    for level in (VERY_EASY, EASY, MEDIUM, HARD):
        s = Solver(grid, clues, level)
        try:
            s.propagate()
        except Contradiction:
            return None
        if s.is_solved():
            return level
    return VERY_HARD if len(search(s, 2, max_nodes)) == 1 else None
