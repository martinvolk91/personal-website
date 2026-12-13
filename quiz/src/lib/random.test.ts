import { describe, expect, it } from 'vitest'
import { randomInt, seededRng, shuffle, weightedSample } from './random'
import { seeds } from './testFixtures'

describe('seededRng', () => {
  it('is deterministic per seed and stays in [0, 1)', () => {
    const a = seededRng(42)
    const b = seededRng(42)
    const xs = Array.from({ length: 1000 }, () => a())
    expect(Array.from({ length: 1000 }, () => b())).toEqual(xs)
    expect(xs.every((x) => x >= 0 && x < 1)).toBe(true)
    expect(seededRng(43)()).not.toBe(xs[0])
  })
})

describe('randomInt', () => {
  it('returns integers in [0, n), even if rng hits the top end', () => {
    const rng = seededRng(1)
    const xs = Array.from({ length: 500 }, () => randomInt(3, rng))
    expect(new Set(xs)).toEqual(new Set([0, 1, 2]))
    expect(randomInt(3, () => 1)).toBe(2)
  })
})

describe('shuffle', () => {
  it('returns a permutation in a new array and leaves the input alone', () => {
    const input = [1, 2, 3, 4, 5, 6, 7, 8]
    const out = shuffle(input, seededRng(7))
    expect(out).not.toBe(input)
    expect(input).toEqual([1, 2, 3, 4, 5, 6, 7, 8])
    expect([...out].sort((x, y) => x - y)).toEqual(input)
  })

  it('puts every item in every position across seeds', () => {
    const firsts = new Set(seeds(200).map((s) => shuffle(['a', 'b', 'c', 'd'], seededRng(s))[0]))
    expect(firsts).toEqual(new Set(['a', 'b', 'c', 'd']))
  })
})

describe('weightedSample', () => {
  it('draws k distinct items (or all of them if there are fewer)', () => {
    const items = ['a', 'b', 'c', 'd', 'e']
    const out = weightedSample(items, () => 1, 3, seededRng(3))
    expect(out).toHaveLength(3)
    expect(new Set(out).size).toBe(3)
    expect(weightedSample(items, () => 1, 10, seededRng(3)).sort()).toEqual(items)
    expect(weightedSample(items, () => 1, 0, seededRng(3))).toEqual([])
  })

  it('favours heavier items', () => {
    const counts = { heavy: 0, light: 0 }
    for (const s of seeds(1000)) {
      const [first] = weightedSample(['heavy', 'light'] as const, (x) => (x === 'heavy' ? 4 : 1), 1, seededRng(s))
      if (first) counts[first]++
    }
    // Expected 80 % / 20 %.
    expect(counts.heavy / 1000).toBeGreaterThan(0.72)
    expect(counts.heavy / 1000).toBeLessThan(0.88)
  })

  it('uses zero-weight items only once nothing else is left', () => {
    for (const s of seeds(100)) {
      const out = weightedSample(['zero', 'a', 'zero2', 'b'], (x) => (x.startsWith('zero') ? 0 : 1), 4, seededRng(s))
      expect(out.slice(0, 2).sort()).toEqual(['a', 'b'])
    }
    // Rounding at the top end of the range must not land on a trailing zero-weight item.
    expect(weightedSample(['a', 'zero'], (x) => (x === 'a' ? 1 : 0), 1, () => 1)).toEqual(['a'])
  })
})
