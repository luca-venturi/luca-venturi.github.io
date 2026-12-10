"""An independent, deliberately naive solution counter used to check the solver.

It shares nothing with ``slitherlink.solver``: plain depth-first search over the
edges in index order, pruning only with the two counting rules, and checking
"one single loop" at the very end. Fine for small boards.
"""


def count_solutions(grid, clues, limit=2):
    ne = grid.num_edges
    state = [None] * ne  # None / True / False
    face_of_edge = grid.edge_faces
    found = []

    def face_ok(f):
        k = clues[f]
        if k is None:
            return True
        lines = sum(1 for e in grid.face_edges[f] if state[e] is True)
        open_ = sum(1 for e in grid.face_edges[f] if state[e] is None)
        return lines <= k <= lines + open_

    def vertex_ok(v):
        lines = sum(1 for e in grid.vertex_edges[v] if state[e] is True)
        open_ = sum(1 for e in grid.vertex_edges[v] if state[e] is None)
        if lines > 2:
            return False
        if open_ == 0 and lines == 1:
            return False
        return True

    def single_loop():
        lines = [e for e in range(ne) if state[e]]
        if not lines:
            return False
        adjacency = {}
        for e in lines:
            a, b = grid.edge_vertices[e]
            adjacency.setdefault(a, []).append(b)
            adjacency.setdefault(b, []).append(a)
        if any(len(n) != 2 for n in adjacency.values()):
            return False
        start = next(iter(adjacency))
        seen, stack = {start}, [start]
        while stack:
            for w in adjacency[stack.pop()]:
                if w not in seen:
                    seen.add(w)
                    stack.append(w)
        return len(seen) == len(adjacency)

    def rec(i):
        if len(found) >= limit:
            return
        if i == ne:
            if single_loop():
                found.append([1 if s else 0 for s in state])
            return
        for value in (True, False):
            state[i] = value
            a, b = grid.edge_vertices[i]
            f, g = face_of_edge[i]
            if (vertex_ok(a) and vertex_ok(b) and face_ok(f)
                    and (g < 0 or face_ok(g))):
                rec(i + 1)
            state[i] = None

    rec(0)
    return found
