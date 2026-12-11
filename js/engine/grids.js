// Boards as planar graphs. Port of python/slitherlink/grids.py: ids of
// vertices, edges, faces and corners are identical in both versions.
//
//   vertex = dot, edge = segment between two dots, face = cell (may hold a clue),
//   corner = a face + one of its vertices (the two face edges meeting there).
// The area beyond the border is not a face; OUTSIDE (-1) stands for it.

export const OUTSIDE = -1;
export const KINDS = ['square', 'hex', 'cairo'];

export class Grid {
  constructor(kind, rows, cols, coords, faceCycles) {
    this.kind = kind;
    this.rows = rows;
    this.cols = cols;
    this.coords = coords.map((p) => [p[0], p[1]]);
    this.numVertices = this.coords.length;
    this.numFaces = faceCycles.length;
    this.faceVertices = faceCycles.map((cycle) => cycle.slice());

    // Edges are numbered in order of first appearance while walking the faces.
    const edgeIds = new Map();
    this.edgeVertices = [];
    this.edgeFaces = [];
    this.faceEdges = [];
    for (let f = 0; f < this.numFaces; f++) {
      const cycle = this.faceVertices[f];
      const k = cycle.length;
      const ids = [];
      for (let i = 0; i < k; i++) {
        const a = cycle[i];
        const b = cycle[(i + 1) % k];
        const lo = Math.min(a, b);
        const hi = Math.max(a, b);
        const key = lo * 4194304 + hi;
        let e = edgeIds.get(key);
        if (e === undefined) {
          e = this.edgeVertices.length;
          edgeIds.set(key, e);
          this.edgeVertices.push([lo, hi]);
          this.edgeFaces.push([f, OUTSIDE]);
        } else if (this.edgeFaces[e][1] === OUTSIDE) {
          this.edgeFaces[e][1] = f;
        } else {
          throw new Error('an edge cannot belong to more than two faces');
        }
        ids.push(e);
      }
      this.faceEdges.push(ids);
    }
    this.numEdges = this.edgeVertices.length;

    this.vertexEdges = Array.from({ length: this.numVertices }, () => []);
    this.edgeVertices.forEach(([a, b], e) => {
      this.vertexEdges[a].push(e);
      this.vertexEdges[b].push(e);
    });

    this.faceNeighbors = this.faceEdges.map((edges, f) => edges.map((e) => this.otherFace(e, f)));

    // Corner i of a face sits at faceVertices[f][i], between the edge arriving
    // at that vertex and the edge leaving it.
    this.corners = [];
    this.faceCorners = Array.from({ length: this.numFaces }, () => []);
    this.vertexCorners = Array.from({ length: this.numVertices }, () => []);
    for (let f = 0; f < this.numFaces; f++) {
      const cycle = this.faceVertices[f];
      const edges = this.faceEdges[f];
      const k = cycle.length;
      for (let i = 0; i < k; i++) {
        const v = cycle[i];
        const slotA = (i - 1 + k) % k;
        const slotB = i;
        const ea = edges[slotA];
        const eb = edges[slotB];
        const c = this.corners.length;
        this.corners.push([f, v, ea, eb]);
        this.faceCorners[f].push([c, slotA, slotB]);
        const vslots = this.vertexEdges[v];
        this.vertexCorners[v].push([c, vslots.indexOf(ea), vslots.indexOf(eb)]);
      }
    }
    this.numCorners = this.corners.length;
  }

  otherFace(e, f) {
    const [a, b] = this.edgeFaces[e];
    return a === f ? b : a;
  }

  faceCenter(f) {
    let x = 0;
    let y = 0;
    for (const v of this.faceVertices[f]) {
      x += this.coords[v][0];
      y += this.coords[v][1];
    }
    const n = this.faceVertices[f].length;
    return [x / n, y / n];
  }
}

export function square(rows, cols) {
  if (rows < 1 || cols < 1) throw new Error('a board needs at least one row and one column');
  const coords = [];
  for (let i = 0; i <= rows; i++) for (let j = 0; j <= cols; j++) coords.push([j, i]);
  const vid = (i, j) => i * (cols + 1) + j;
  const faces = [];
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      faces.push([vid(r, c), vid(r, c + 1), vid(r + 1, c + 1), vid(r + 1, c)]);
    }
  }
  return new Grid('square', rows, cols, coords, faces);
}

// Faces given as cycles of exact lattice points (arrays of integers). Equal
// points become one vertex, numbered in order of first appearance.
function fromLattice(kind, rows, cols, facePoints, scale) {
  const vertexIds = new Map();
  const coords = [];
  const cycles = facePoints.map((points) => points.map((p) => {
    const key = p.join(',');
    let v = vertexIds.get(key);
    if (v === undefined) {
      v = coords.length;
      vertexIds.set(key, v);
      coords.push(scale(p));
    }
    return v;
  }));
  return new Grid(kind, rows, cols, coords, cycles);
}

export function hexagonal(rows, cols) {
  if (rows < 1 || cols < 1) throw new Error('a board needs at least one row and one column');
  const offsets = [[0, -2], [1, -1], [1, 1], [0, 2], [-1, 1], [-1, -1]];
  const faces = [];
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const cx = 2 * c + (r & 1) + 1;
      const cy = 3 * r + 2;
      faces.push(offsets.map(([dx, dy]) => [cx + dx, cy + dy]));
    }
  }
  const halfRoot3 = Math.sqrt(3) / 2;
  return fromLattice('hex', rows, cols, faces, (p) => [p[0] * halfRoot3, p[1] * 0.5]);
}

export function cairo(rows, cols) {
  if (rows < 1 || cols < 1) throw new Error('a board needs at least one row and one column');
  // Two pentagons share a short edge in each square of a checkerboard.
  // Their tips interlock with the pairs rotated by 90 degrees next to them.
  // A lattice point [ax, bx, ay, by] is ((ax*sqrt3+bx)/2, (ay*sqrt3+by)/2).
  const left = [0, 1, 1, 0];
  const right = [2, -1, 1, 0];
  const horizontal = [
    [[1, 0, 0, -1], [2, 0, 0, 0], right, left, [0, 0, 0, 0]],
    [[1, 0, 2, 1], [0, 0, 2, 0], left, right, [2, 0, 2, 0]],
  ];
  const vertical = horizontal.map((face) => face.map(([ax, bx, ay, by]) => [2 - ay, -by, ax, bx]));
  const faces = [];
  for (let r = 0; r < rows; r++) {
    for (let c = 0; c < cols; c++) {
      const pair = (r + c) % 2 === 0 ? horizontal : vertical;
      for (const face of pair) {
        faces.push(face.map(([ax, bx, ay, by]) => [ax + 2 * c, bx, ay + 2 * r, by]));
      }
    }
  }
  const root3 = Math.sqrt(3);
  return fromLattice('cairo', rows, cols, faces,
    ([ax, bx, ay, by]) => [(ax * root3 + bx) / 2, (ay * root3 + by) / 2]);
}

export function makeGrid(kind, rows, cols) {
  if (kind === 'square') return square(rows, cols);
  if (kind === 'hex') return hexagonal(rows, cols);
  if (kind === 'cairo') return cairo(rows, cols);
  throw new Error(`unknown grid kind ${kind}`);
}
