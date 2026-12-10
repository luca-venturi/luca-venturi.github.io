// Daily puzzles, and which puzzles to keep ready: plain functions with no page
// or storage access, so that tools/web.test.mjs can check them.

// The board sizes on offer. Octagon boards have about twice as many cells as
// square boards of the same size, so they stop at 15 x 15.
export const SIZES = { square: [7, 10, 15, 20], hex: [7, 10, 15, 20], octagon: [7, 10, 15] };
export const SHAPES = ['square', 'hex', 'octagon']; // this order is part of the daily seeds

// A day on the player's own calendar, as 'YYYY-MM-DD'. The daily puzzles change
// at local midnight.
export function today(now = new Date()) {
  const pad = (n) => String(n).padStart(2, '0');
  return `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
}

// The seed of a daily puzzle depends only on the date, the shape, the size and
// the level, so everyone gets the same puzzle on the same day.
export function dailySeed(date, spec) {
  const [y, m, d] = date.split('-').map(Number);
  const day = Math.round((Date.UTC(y, m - 1, d) - Date.UTC(2000, 0, 1)) / 86400000);
  return day * 1000 + SHAPES.indexOf(spec.kind) * 300 + spec.rows * 10 + spec.level;
}

export const dailyKey = (spec) => `${spec.kind}-${spec.rows}-${spec.level}`;

// The daily named by a 'daily:hex-10-3' mark, or null.
export function dailyFromMark(mark) {
  const m = /^daily:(square|hex|octagon)-(\d+)-([1-5])$/.exec(mark || '');
  if (!m || !SIZES[m[1]].includes(Number(m[2]))) return null;
  return { kind: m[1], rows: Number(m[2]), cols: Number(m[2]), level: Number(m[3]) };
}

// Rough cost of making a puzzle, relative: the shape (cells per size squared,
// and how hard they are to fill) times the level.
const SHAPE_COST = { square: 1, hex: 1.5, octagon: 3 };
const LEVEL_COST = [0, 1, 8, 9, 40, 60];
const QUICK = 10000; // below this cost a puzzle takes well under a second

// The puzzles to keep ready, most wanted first, for the PuzzleStock:
// - the daily selected in the panel (when the panel is on Daily), and two
//   practice puzzles for the selected settings (one for now, one for later);
// - then today's dailies (every shape) and one practice puzzle for every size
//   and difficulty of the selected shape: the quick ones first, smallest
//   first, so that they are all ready within a second or two; then the slow
//   ones, slowest first, which with several workers fills the stock soonest.
// Dailies already played (keys in `played`) are saved with their game and
// need no copy. selection: { kind, size, level, mode }.
export function stockTargets(selection, played, date) {
  const target = (kind, size, level, count, daily) => {
    const spec = { kind, rows: size, cols: size, level };
    if (daily && played[dailyKey(spec)]) return null;
    return { settings: spec, seed: daily ? dailySeed(date, spec) : null, count };
  };
  const { kind, size, level } = selection;
  const first = [selection.mode === 'daily' && target(kind, size, level, 1, true), target(kind, size, level, 2, false)];
  const rest = [];
  for (const k of SHAPES) {
    for (const s of SIZES[k]) {
      for (let l = 1; l <= 5; l++) {
        rest.push(target(k, s, l, 1, true));
        if (k === kind) rest.push(target(k, s, l, 1, false));
      }
    }
  }
  const cost = ({ settings: s }) => SHAPE_COST[s.kind] * s.rows * s.rows * LEVEL_COST[s.level];
  const order = (t) => (cost(t) < QUICK ? cost(t) : 1e9 - cost(t));
  return [...first.filter(Boolean), ...rest.filter(Boolean).sort((a, b) => order(a) - order(b))];
}
