/** A source of uniform random numbers in [0, 1), like Math.random. */
export type Rng = () => number

export const defaultRng: Rng = Math.random

/** Small deterministic PRNG (mulberry32), for tests. */
export function seededRng(seed: number): Rng {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6d2b79f5) >>> 0
    let t = a
    t = Math.imul(t ^ (t >>> 15), t | 1)
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61)
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

export function randomInt(n: number, rng: Rng = defaultRng): number {
  return Math.min(n - 1, Math.floor(rng() * n))
}

/** Fisher–Yates shuffle into a new array. */
export function shuffle<T>(items: readonly T[], rng: Rng = defaultRng): T[] {
  const a = items.slice()
  for (let i = a.length - 1; i > 0; i--) {
    const j = randomInt(i + 1, rng)
    const tmp = a[i] as T
    a[i] = a[j] as T
    a[j] = tmp
  }
  return a
}

/**
 * Picks up to k distinct items, each draw proportional to its weight among
 * the items not drawn yet (weighted sampling without replacement).
 * Items with weight <= 0 are only used when nothing else is left.
 */
export function weightedSample<T>(items: readonly T[], weight: (item: T) => number, k: number, rng: Rng = defaultRng): T[] {
  const pool = items.map((item) => ({ item, w: Math.max(0, weight(item)) }))
  const out: T[] = []
  while (out.length < k && pool.length > 0) {
    const total = pool.reduce((s, p) => s + p.w, 0)
    let idx: number
    if (total <= 0) {
      idx = randomInt(pool.length, rng)
    } else {
      let r = rng() * total
      idx = pool.length - 1
      for (let i = 0; i < pool.length; i++) {
        r -= (pool[i] as { w: number }).w
        if (r < 0) {
          idx = i
          break
        }
      }
      // Never land on a zero-weight item while positive weights remain.
      while ((pool[idx] as { w: number }).w <= 0 && idx > 0) idx--
    }
    out.push((pool[idx] as { item: T }).item)
    pool.splice(idx, 1)
  }
  return out
}
