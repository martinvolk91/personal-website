import { describe, expect, it } from 'vitest'
import type { CatalogueImage } from '../types'
import { seededRng } from './random'
import { roundLength, selectImages } from './selection'
import { countBy, makeImages, seeds } from './testFixtures'

const classOf = (img: CatalogueImage) => img.class_id
const ids = (imgs: readonly CatalogueImage[]) => imgs.map((i) => i.id)

/** A same-class pair in a row is only allowed once every other class has run out. */
function expectNoAvoidableRepeats(out: readonly CatalogueImage[], all: readonly CatalogueImage[]) {
  const totals = countBy(all, classOf)
  for (let i = 1; i < out.length; i++) {
    const cls = (out[i] as CatalogueImage).class_id
    if (cls !== (out[i - 1] as CatalogueImage).class_id) continue
    const usedSoFar = countBy(out.slice(0, i), classOf)
    for (const [other, total] of Object.entries(totals)) {
      if (other !== cls) expect(usedSoFar[other] ?? 0, `${cls} repeated at ${i} while ${other} was left`).toBe(total)
    }
  }
}

describe('roundLength', () => {
  it('caps the round size at the number of images', () => {
    expect(roundLength(10, 354)).toBe(10)
    expect(roundLength(20, 7)).toBe(7)
    expect(roundLength('all', 354)).toBe(354)
    expect(roundLength(10, 0)).toBe(0)
  })
})

describe('selectImages: edge cases', () => {
  const images = makeImages({ a: 3, b: 3 })

  it('returns nothing for count <= 0 or no images', () => {
    expect(selectImages(images, 0, seededRng(1))).toEqual([])
    expect(selectImages(images, -3, seededRng(1))).toEqual([])
    expect(selectImages([], 10, seededRng(1))).toEqual([])
  })

  it('is deterministic for a given seed', () => {
    expect(ids(selectImages(images, 4, seededRng(5)))).toEqual(ids(selectImages(images, 4, seededRng(5))))
  })
})

describe('selectImages: partial rounds', () => {
  const images = makeImages({ a: 30, b: 12, c: 7, d: 3, e: 2 })

  it('asks each of 5 classes exactly twice in 10 questions, no repeats, no class twice in a row', () => {
    for (const s of seeds(50)) {
      const out = selectImages(images, 10, seededRng(s))
      expect(out).toHaveLength(10)
      expect(new Set(ids(out)).size).toBe(10)
      expect(countBy(out, classOf)).toEqual({ a: 2, b: 2, c: 2, d: 2, e: 2 })
      for (let i = 1; i < out.length; i++) expect(classOf(out[i] as CatalogueImage)).not.toBe(classOf(out[i - 1] as CatalogueImage))
    }
  })

  it('uses a class with fewer images than its share only as often as it can', () => {
    const few = makeImages({ single: 1, b: 6, c: 6 })
    for (const s of seeds(30)) {
      const out = selectImages(few, 9, seededRng(s))
      expect(new Set(ids(out)).size).toBe(9)
      expect(countBy(out, classOf)).toEqual({ single: 1, b: 4, c: 4 })
      expectNoAvoidableRepeats(out, few)
    }
  })

  it('only repeats a class back to back once the others are used up', () => {
    const skewed = makeImages({ a: 20, b: 3, c: 2 })
    for (const s of seeds(30)) {
      const out = selectImages(skewed, 15, seededRng(s))
      expect(out).toHaveLength(15)
      expect(new Set(ids(out)).size).toBe(15)
      expectNoAvoidableRepeats(out, skewed)
    }
  })
})

describe('selectImages: whole catalogue', () => {
  const sizes = { big: 40, mid: 20, small: 10, tiny: 6, one: 1, few: 3 }
  const images = makeImages(sizes)
  const n = images.length

  it('uses every image exactly once when count >= number of images', () => {
    for (const count of [n, n + 25]) {
      const out = selectImages(images, count, seededRng(count))
      expect(out).toHaveLength(n)
      expect(ids(out).sort()).toEqual(ids(images).sort())
    }
  })

  // A plain shuffle breaks these bounds in about a third of seeds; the stratified
  // design in none of 20000.
  it('spreads each class over the whole round instead of piling it up', () => {
    for (const s of seeds(30)) {
      const out = selectImages(images, n, seededRng(s))
      // Each quarter of the round holds about a quarter of each class.
      const quarter = n / 4
      for (let q = 0; q < 4; q++) {
        const counts = countBy(out.slice(Math.round(q * quarter), Math.round((q + 1) * quarter)), classOf)
        for (const [cls, size] of Object.entries(sizes)) {
          expect(Math.abs((counts[cls] ?? 0) - size / 4), `${cls} in quarter ${q + 1}, seed ${s}`).toBeLessThanOrEqual(3)
        }
      }
      // The biggest class (half the round) never leaves a long gap.
      const bigAt = out.flatMap((img, i) => (img.class_id === 'big' ? [i] : []))
      const gaps = bigAt.slice(1).map((p, i) => p - (bigAt[i] as number))
      expect(Math.max(bigAt[0] as number, ...gaps, n - 1 - (bigAt.at(-1) as number))).toBeLessThanOrEqual(8)
    }
  })
})
