import { describe, expect, it } from 'vitest'
import type { Box, Mode } from '../types'
import { seededRng } from './random'
import { ZOOM_MAX_POINTS, buildRound, formatPercent, formatSeconds, zoomPoints } from './round'
import { CLASSES, makeCatalogue } from './testFixtures'
import { FULL_BOX } from './zoom'

const NBSP = ' '
const cat = makeCatalogue(CLASSES, { 'vw-golf-7': 9, 'vw-golf-8': 8, 'vw-polo-6': 7, 'skoda-octavia-4': 5, 'bmw-3-g20': 6 })

describe('zoomPoints', () => {
  it('gives 4/3/2/1 points for stage 0–3 and 0 otherwise', () => {
    expect([0, 1, 2, 3, 4, -1, 1.5].map(zoomPoints)).toEqual([4, 3, 2, 1, 0, 0, 0])
    expect(ZOOM_MAX_POINTS).toBe(4)
  })
})

describe('buildRound', () => {
  it.each([
    [10, 10],
    [20, 20],
    ['all', 35],
  ] as const)('round size %j has %i questions', (size, length) => {
    const round = buildRound(cat, 'full', size, seededRng(3))
    expect(round).toHaveLength(length)
    expect(new Set(round.map((q) => q.image.id)).size).toBe(length)
  })

  it('caps the round at the number of images', () => {
    const small = makeCatalogue(CLASSES, { 'vw-golf-7': 3, 'bmw-3-g20': 4 })
    expect(buildRound(small, 'flash', 10, seededRng(1))).toHaveLength(7)
  })

  it('gives each question four options including the right one', () => {
    for (const q of buildRound(cat, 'flash', 20, seededRng(4))) {
      expect(q.options).toHaveLength(4)
      expect(q.options).toContain(q.image.class_id)
    }
  })

  it.each(['full', 'flash'] as Mode[])('has no zoom boxes in %s mode', (mode) => {
    expect(buildRound(cat, mode, 10, seededRng(5)).every((q) => q.zoom === undefined)).toBe(true)
  })

  it('has four zoom stages per question in zoom mode, ending at the full photo', () => {
    for (const q of buildRound(cat, 'zoom', 10, seededRng(6))) {
      expect(q.zoom).toHaveLength(4)
      const zoom = q.zoom as Box[]
      expect(zoom[3]).toEqual(FULL_BOX)
      expect((zoom[0] as Box)[2] - (zoom[0] as Box)[0]).toBeLessThan(1)
    }
  })

  it('is deterministic for a given seed', () => {
    const a = buildRound(cat, 'zoom', 10, seededRng(8))
    const b = buildRound(cat, 'zoom', 10, seededRng(8))
    expect(b).toEqual(a)
  })
})

describe('formatPercent', () => {
  it('formats a share as Austrian German percent with a non-breaking space', () => {
    expect(formatPercent(0.78)).toBe(`78${NBSP}%`)
    expect(formatPercent(0)).toBe(`0${NBSP}%`)
    expect(formatPercent(1)).toBe(`100${NBSP}%`)
    expect(formatPercent(2 / 3)).toBe(`67${NBSP}%`)
  })

  it('shows a dash for null', () => {
    expect(formatPercent(null)).toBe('–')
  })
})

describe('formatSeconds', () => {
  it('uses a decimal comma and drops trailing zeros', () => {
    expect(formatSeconds(0.5)).toBe('0,5 s')
    expect(formatSeconds(2)).toBe('2 s')
    expect(formatSeconds(10)).toBe('10 s')
  })
})
