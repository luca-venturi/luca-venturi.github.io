// Run the JavaScript engine from the command line (used by the parity tests).
//
//   node tools/engine-cli.mjs generate square 7 7 3 42     -> one puzzle as JSON
//   node tools/engine-cli.mjs rng 1 5                      -> first 5 numbers of seed 1
//   echo '{"op":"generate",...}' | node tools/engine-cli.mjs batch   -> JSON lines in/out
import { createInterface } from 'node:readline';
import { generate } from '../js/engine/generator.js';
import { makeGrid } from '../js/engine/grids.js';
import { Rng } from '../js/engine/rng.js';
import { grade, Solver, CONTRADICTION } from '../js/engine/solver.js';

const parseClues = (text) => Array.from(text, (ch) => (ch === '.' ? null : Number(ch)));

function run(req) {
  if (req.op === 'generate') {
    const stats = {};
    const p = generate(req.kind, req.rows, req.cols, req.level, req.seed, { stats });
    return { ...p, attempts: stats.attempts, seconds: stats.seconds };
  }
  if (req.op === 'grade') {
    return { level: grade(makeGrid(req.kind, req.rows, req.cols), parseClues(req.clues)) };
  }
  if (req.op === 'solve') {
    const s = new Solver(makeGrid(req.kind, req.rows, req.cols), parseClues(req.clues), req.level);
    try {
      s.propagate();
    } catch (err) {
      if (err === CONTRADICTION) return { contradiction: true };
      throw err;
    }
    return { solved: s.isSolved(), edges: Array.from(s.edges).join(''), shade: Array.from(s.shade).join(''),
      corner: Array.from(s.corner).join(','), deductions: s.deductions };
  }
  if (req.op === 'rng') {
    const r = new Rng(req.seed);
    return { values: Array.from({ length: req.count }, () => r.nextU32()) };
  }
  if (req.op === 'grid') {
    const g = makeGrid(req.kind, req.rows, req.cols);
    return { edgeVertices: g.edgeVertices, edgeFaces: g.edgeFaces, faceEdges: g.faceEdges, corners: g.corners,
      vertexCorners: g.vertexCorners, coords: g.coords };
  }
  throw new Error(`unknown op ${req.op}`);
}

const [cmd, ...args] = process.argv.slice(2);
if (cmd === 'batch') {
  const rl = createInterface({ input: process.stdin });
  rl.on('line', (line) => {
    if (line.trim()) process.stdout.write(`${JSON.stringify(run(JSON.parse(line)))}\n`);
  });
} else if (cmd === 'generate') {
  const [kind, rows, cols, level, seed] = args;
  console.log(JSON.stringify(run({ op: 'generate', kind, rows: +rows, cols: +cols, level: +level, seed: +seed })));
} else if (cmd === 'rng') {
  console.log(JSON.stringify(run({ op: 'rng', seed: +args[0], count: +(args[1] || 5) })));
} else {
  console.log('usage: node tools/engine-cli.mjs generate KIND ROWS COLS LEVEL SEED | rng SEED [N] | batch');
  process.exitCode = 1;
}
