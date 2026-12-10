"""Random loops: the hidden solutions of generated puzzles.

Colour every face as *inside* or *outside* the loop. A colouring describes a
single valid loop exactly when:

1. the inside faces are connected,
2. the outside faces are all connected to the area beyond the border (no holes),
3. no dot is touched twice by the loop (at most two loop edges per dot).

The loop is then the set of edges that separate an inside face from an outside
face (the area beyond the border counts as outside).

We grow the inside region one face at a time from a random face, only adding
faces that keep the three properties. Faces touching the region along a single
edge are preferred: this produces long, winding loops, which make better
puzzles than compact blobs.

A loop that leaves a large area untouched gives a dull puzzle (a big empty
patch of the board), so such loops are thrown away and grown again.
"""

from .grids import OUTSIDE

# Relative chance of adding a face, by how many of its edges touch the region.
GROWTH_WEIGHTS = [0, 20, 3, 1, 1, 1, 1, 1, 1]
MAX_GAP = 2  # every face must be within 2 steps of a face touching the loop
TRIES = 30


def random_loop(grid, rng):
    """Return ``inside`` (one boolean per face) for a loop that covers the board well."""
    best, best_gap = None, None
    for _ in range(TRIES):
        inside = grow_region(grid, rng)
        gap = largest_gap(grid, loop_edges(grid, inside))
        if gap <= MAX_GAP:
            return inside
        if best is None or gap < best_gap:
            best, best_gap = inside, gap
    return best


def largest_gap(grid, on_loop):
    """How many steps the face farthest from the loop is away from it."""
    nf = grid.num_faces
    dist = [-1] * nf
    queue = []
    for f in range(nf):
        if any(on_loop[e] for e in grid.face_edges[f]):
            dist[f] = 0
            queue.append(f)
    i = 0
    while i < len(queue):
        f = queue[i]
        i += 1
        for h in grid.face_neighbors[f]:
            if h != OUTSIDE and dist[h] < 0:
                dist[h] = dist[f] + 1
                queue.append(h)
    return max(dist)


def grow_region(grid, rng, fill_percent=None):
    """One growth of the inside region. ``fill_percent`` defaults to 50-70."""
    nf = grid.num_faces
    if fill_percent is None:
        fill_percent = 50 + rng.below(21)
    target = max(1, nf * fill_percent // 100)
    border = [f for f in range(nf) if OUTSIDE in grid.face_neighbors[f]]

    inside = [False] * nf
    inside[rng.below(nf)] = True
    count = 1
    while count < target:
        candidates, weights = [], []
        for f in range(nf):
            if inside[f]:
                continue
            touching = 0
            for h in grid.face_neighbors[f]:
                if h != OUTSIDE and inside[h]:
                    touching += 1
            if touching:
                candidates.append(f)
                weights.append(GROWTH_WEIGHTS[min(touching, len(GROWTH_WEIGHTS) - 1)])
        grown = False
        while candidates:
            i = rng.weighted(weights)
            f = candidates[i]
            if _can_grow(grid, inside, f, border, nf - count - 1):
                inside[f] = True
                count += 1
                grown = True
                break
            candidates.pop(i)
            weights.pop(i)
        if not grown:
            break
    return inside


def _can_grow(grid, inside, f, border, outside_left):
    """Can face ``f`` join the inside region without breaking a property?"""

    def is_in(x):
        return x == f or (x != OUTSIDE and inside[x])

    # Property 3: every dot of f keeps at most two loop edges.
    for v in grid.face_vertices[f]:
        degree = 0
        for e in grid.vertex_edges[v]:
            a, b = grid.edge_faces[e]
            if is_in(a) != is_in(b):
                degree += 1
        if degree > 2:
            return False

    # Property 2: the remaining outside faces still reach the border.
    seen = bytearray(grid.num_faces)
    stack = []
    for b in border:
        if b != f and not inside[b]:
            seen[b] = 1
            stack.append(b)
    reached = len(stack)
    while stack:
        x = stack.pop()
        for h in grid.face_neighbors[x]:
            if h != OUTSIDE and h != f and not seen[h] and not inside[h]:
                seen[h] = 1
                stack.append(h)
                reached += 1
    return reached == outside_left


def loop_edges(grid, inside):
    """Edges on the loop described by ``inside``: a list of booleans, one per edge."""
    result = []
    for a, b in grid.edge_faces:
        ia = a != OUTSIDE and inside[a]
        ib = b != OUTSIDE and inside[b]
        result.append(ia != ib)
    return result


def clues_for(grid, on_loop):
    """The full clue of every face: how many of its edges are on the loop."""
    return [sum(1 for e in grid.face_edges[f] if on_loop[e]) for f in range(grid.num_faces)]
