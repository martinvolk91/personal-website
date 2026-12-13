import { describe, expect, it } from 'vitest'
import type { AnswerResult } from '../types'
import { accuracy, addResults, classRows, emptyStats, parseStats, roundTallies } from './stats'
import { CLASSES } from './testFixtures'

const answer = (classId: string, correct: boolean, colour?: boolean): AnswerResult => ({
  imageId: `${classId}#1`,
  classId,
  picked: [correct ? classId : 'other'],
  correct,
  ...(colour === undefined ? {} : { colourAsked: true, colourPicked: 'GRA', colourCorrect: colour }),
})

describe('addResults / roundTallies', () => {
  const results = [
    answer('vw-golf-7', true, true),
    answer('vw-golf-7', false, false),
    answer('bmw-3-g20', true),
    answer('vw-golf-8', false, true),
  ]

  it('adds up totals, per-class tallies and colour (only where it was asked)', () => {
    expect(roundTallies(results)).toEqual({
      version: 1,
      total: { asked: 4, correct: 2 },
      perClass: {
        'vw-golf-7': { asked: 2, correct: 1 },
        'bmw-3-g20': { asked: 1, correct: 1 },
        'vw-golf-8': { asked: 1, correct: 0 },
      },
      colour: { asked: 3, correct: 2 },
    })
  })

  it('accumulates onto existing stats without mutating them', () => {
    const before = roundTallies(results)
    const snapshot = structuredClone(before)
    const after = addResults(before, [answer('vw-golf-7', true), answer('skoda-octavia-4', true)])
    expect(before).toEqual(snapshot)
    expect(after.total).toEqual({ asked: 6, correct: 4 })
    expect(after.perClass['vw-golf-7']).toEqual({ asked: 3, correct: 2 })
    expect(after.perClass['skoda-octavia-4']).toEqual({ asked: 1, correct: 1 })
    expect(after.colour).toEqual(before.colour)
  })

  it('counts a colour answer without colourCorrect as wrong', () => {
    const r: AnswerResult = { imageId: 'x', classId: 'bmw-3-g20', picked: [], correct: false, colourAsked: true }
    expect(roundTallies([r]).colour).toEqual({ asked: 1, correct: 0 })
  })
})

describe('accuracy', () => {
  it('is the share of correct answers, or null if nothing was asked', () => {
    expect(accuracy({ asked: 4, correct: 3 })).toBe(0.75)
    expect(accuracy({ asked: 0, correct: 0 })).toBeNull()
  })
})

describe('classRows', () => {
  it('lists asked classes, worst accuracy first, then most asked, then label', () => {
    const rows = classRows(
      {
        'vw-golf-7': { asked: 4, correct: 3 },
        'vw-golf-8': { asked: 2, correct: 0 },
        'vw-polo-6': { asked: 0, correct: 0 },
        'bmw-3-g20': { asked: 8, correct: 6 },
        'skoda-octavia-4': { asked: 4, correct: 3 },
        'removed-class': { asked: 9, correct: 0 },
      },
      CLASSES,
    )
    expect(rows.map((r) => r.classId)).toEqual(['vw-golf-8', 'bmw-3-g20', 'skoda-octavia-4', 'vw-golf-7'])
    expect(rows[0]).toEqual({ classId: 'vw-golf-8', label: 'Volkswagen Golf VIII', years: 'seit 2019', asked: 2, correct: 0, accuracy: 0 })
  })
})

describe('parseStats', () => {
  it('round-trips stored stats', () => {
    const stats = roundTallies([answer('vw-golf-7', true, false), answer('bmw-3-g20', false)])
    expect(parseStats(JSON.stringify(stats))).toEqual(stats)
  })

  it.each([
    ['null', null],
    ['empty string', ''],
    ['garbage', '{not json'],
    ['JSON null', 'null'],
    ['a number', '42'],
    ['wrong version', JSON.stringify({ ...emptyStats(), version: 2 })],
    ['negative total', JSON.stringify({ ...emptyStats(), total: { asked: -1, correct: 0 } })],
    ['non-numeric total', JSON.stringify({ ...emptyStats(), total: { asked: 'NaN', correct: 0 } })],
    ['more correct than asked', JSON.stringify({ ...emptyStats(), total: { asked: 2, correct: 3 } })],
  ])('returns empty stats for %s', (_, json) => {
    expect(parseStats(json)).toEqual(emptyStats())
  })

  it('drops bad per-class and colour tallies but keeps the good ones', () => {
    const json = JSON.stringify({
      version: 1,
      total: { asked: 5, correct: 3, extra: 'ignored' },
      perClass: { a: { asked: 2, correct: 1 }, b: { asked: -2, correct: 1 }, c: { asked: null, correct: 1 }, d: 'x' },
      colour: { asked: 'lots', correct: 1 },
    })
    expect(parseStats(json)).toEqual({
      version: 1,
      total: { asked: 5, correct: 3 },
      perClass: { a: { asked: 2, correct: 1 } },
      colour: { asked: 0, correct: 0 },
    })
  })
})
