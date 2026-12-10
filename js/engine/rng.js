// Mulberry32: a tiny deterministic 32-bit PRNG. Port of python/slitherlink/rng.py;
// the same seed gives the same numbers in both languages (integer maths only).

export class Rng {
  constructor(seed) {
    this.state = seed >>> 0;
  }

  nextU32() {
    this.state = (this.state + 0x6D2B79F5) >>> 0;
    let t = this.state;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return (t ^ (t >>> 14)) >>> 0;
  }

  // Integer in [0, n) for 1 <= n < 2**21 (exact: the product stays below 2**53).
  below(n) {
    return Math.floor((this.nextU32() * n) / 4294967296);
  }

  choice(items) {
    return items[this.below(items.length)];
  }

  shuffle(items) {
    for (let i = items.length - 1; i > 0; i--) {
      const j = this.below(i + 1);
      const tmp = items[i];
      items[i] = items[j];
      items[j] = tmp;
    }
    return items;
  }

  weighted(weights) {
    let total = 0;
    for (const w of weights) total += w;
    let r = this.below(total);
    for (let i = 0; i < weights.length; i++) {
      if (r < weights[i]) return i;
      r -= weights[i];
    }
    throw new Error('weights must contain a positive value');
  }
}
