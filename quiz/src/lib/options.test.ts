import { describe, expect, it } from 'vitest'
import type { CarClass } from '../types'
import { MAX_OPTIONS, distractorWeight, makeOptions } from './options'
import { seededRng } from './random'
import { CLASSES, makeClass, seeds } from './testFixtures'

const byId = (id: string) => CLASSES.find((c) => c.id === id) as CarClass

describe('distractorWeight', () => {
  it('ranks same make and model > same make > other make (case and spaces ignored)', () => {
    const golf7 = byId('vw-golf-7')
    expect(distractorWeight(golf7, byId('vw-golf-8'))).toBe(4)
    expect(distractorWeight(golf7, byId('vw-polo-6'))).toBe(3)
    expect(distractorWeight(golf7, byId('bmw-3-g20'))).toBe(1)
    expect(distractorWeight(golf7, makeClass('x', ' volkswagen ', 'Passat'))).toBe(3)
  })
})

describe('makeOptions', () => {
  it('returns the correct class plus three distinct distractors', () => {
    for (const s of seeds(50)) {
      const opts = makeOptions('skoda-octavia-4', CLASSES, seededRng(s))
      expect(opts).toHaveLength(MAX_OPTIONS)
      expect(new Set(opts).size).toBe(MAX_OPTIONS)
      expect(opts).toContain('skoda-octavia-4')
      for (const id of opts) expect(CLASSES.map((c) => c.id)).toContain(id)
    }
  })

  it('returns fewer options when there are fewer classes', () => {
    const two = CLASSES.slice(3)
    expect(makeOptions('bmw-3-g20', two, seededRng(1)).sort()).toEqual(['bmw-3-g20', 'skoda-octavia-4'])
    expect(makeOptions('bmw-3-g20', [byId('bmw-3-g20')], seededRng(1))).toEqual(['bmw-3-g20'])
  })

  it('shuffles the correct answer into every position', () => {
    const positions = new Set(seeds(200).map((s) => makeOptions('vw-golf-7', CLASSES, seededRng(s)).indexOf('vw-golf-7')))
    expect(positions).toEqual(new Set([0, 1, 2, 3]))
  })

  it('prefers same-make distractors without excluding other makes', () => {
    const vw = Array.from({ length: 6 }, (_, i) => makeClass(`vw-${i}`, 'Volkswagen', `VW model ${i}`))
    const other = Array.from({ length: 6 }, (_, i) => makeClass(`other-${i}`, `Make ${i}`))
    const classes = [...vw, ...other]
    let sameMake = 0
    let otherMake = 0
    for (const s of seeds(500)) {
      for (const id of makeOptions('vw-0', classes, seededRng(s))) {
        if (id === 'vw-0') continue
        if (id.startsWith('vw-')) sameMake++
        else otherMake++
      }
    }
    // By chance 5 of the 11 other classes (45 %) are Volkswagen.
    expect(sameMake / (sameMake + otherMake)).toBeGreaterThan(0.6)
    expect(otherMake).toBeGreaterThan(100)
  })

  it('works with dozens of classes', () => {
    const classes = Array.from({ length: 60 }, (_, i) => makeClass(`c${i}`, `Make ${i % 7}`))
    const opts = makeOptions('c33', classes, seededRng(9))
    expect(opts).toHaveLength(4)
    expect(new Set(opts).size).toBe(4)
    expect(opts).toContain('c33')
  })

  it('throws on an unknown class id', () => {
    expect(() => makeOptions('nope', CLASSES, seededRng(1))).toThrow(/unknown class nope/)
  })
})
