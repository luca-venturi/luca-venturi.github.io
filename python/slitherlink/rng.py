"""A tiny deterministic random number generator (Mulberry32).

Python's ``random`` module cannot be reproduced in the browser, so the generator
uses this 32-bit PRNG instead. ``js/engine/rng.js`` implements the very same
algorithm: with the same seed, Python and JavaScript draw the same numbers and
therefore generate the same puzzles.

Only integer arithmetic is used (no floats), which keeps both versions exact.
"""

MASK32 = 0xFFFFFFFF


def _imul(a, b):
    """32-bit multiplication, like JavaScript's Math.imul (as unsigned)."""
    return (a * b) & MASK32


class Rng:
    def __init__(self, seed):
        self.state = int(seed) & MASK32

    def next_u32(self):
        """Next pseudo-random integer in [0, 2**32)."""
        self.state = (self.state + 0x6D2B79F5) & MASK32
        t = self.state
        t = _imul(t ^ (t >> 15), t | 1)
        t ^= (t + _imul(t ^ (t >> 7), t | 61)) & MASK32
        return (t ^ (t >> 14)) & MASK32

    def below(self, n):
        """Uniform-ish integer in [0, n) for 1 <= n < 2**21."""
        return (self.next_u32() * n) >> 32

    def choice(self, items):
        return items[self.below(len(items))]

    def shuffle(self, items):
        """Fisher-Yates shuffle, in place."""
        for i in range(len(items) - 1, 0, -1):
            j = self.below(i + 1)
            items[i], items[j] = items[j], items[i]
        return items

    def weighted(self, weights):
        """Index i chosen with probability weights[i] / sum(weights) (integer weights)."""
        total = sum(weights)
        r = self.below(total)
        for i, w in enumerate(weights):
            if r < w:
                return i
            r -= w
        raise ValueError("weights must contain a positive value")
