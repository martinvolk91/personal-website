import { describe, expect, it } from 'vitest'
import { DEFAULT_SETTINGS, normaliseFlashSeconds, parseSettings } from './settings'

describe('normaliseFlashSeconds', () => {
  it.each([
    [2, 2],
    [0.5, 0.5],
    [10, 10],
    [1.2, 1],
    [1.3, 1.5],
    [0.75, 1],
    [0.1, 0.5],
    [-4, 0.5],
    [10.3, 10],
    [99, 10],
    ['1,5', 1.5],
    ['2.5', 2.5],
    [' 3 ', 3],
  ])('%j → %j', (input, expected) => {
    expect(normaliseFlashSeconds(input)).toBe(expected)
  })

  it.each([['abc'], [NaN], [Infinity], [null], [undefined], [true], [{}]])('%j is not a number → null', (input) => {
    expect(normaliseFlashSeconds(input)).toBeNull()
  })

  // Doc: "null if not a number". Number('') and Number('  ') are 0 in JavaScript,
  // so a cleared input field would otherwise become 0.5 s.
  it.each([[''], ['   ']])('blank string %j is not a number → null', (input) => {
    expect(normaliseFlashSeconds(input)).toBeNull()
  })
})

describe('parseSettings', () => {
  it('defaults to "Ganzes Bild", 10 questions, 2 s, no colour question', () => {
    expect(DEFAULT_SETTINGS).toEqual({ mode: 'full', roundSize: 10, flashSeconds: 2, askColour: false })
    expect(parseSettings(null)).toEqual(DEFAULT_SETTINGS)
  })

  it('returns a fresh copy of the defaults', () => {
    const s = parseSettings(null)
    s.flashSeconds = 7
    expect(DEFAULT_SETTINGS.flashSeconds).toBe(2)
  })

  it('reads valid stored settings', () => {
    expect(parseSettings(JSON.stringify({ mode: 'zoom', roundSize: 'all', flashSeconds: 4.5, askColour: true }))).toEqual({
      mode: 'zoom',
      roundSize: 'all',
      flashSeconds: 4.5,
      askColour: true,
    })
    expect(parseSettings(JSON.stringify({ roundSize: 20 })).roundSize).toBe(20)
  })

  it('only accepts the modes full, flash and zoom', () => {
    expect(parseSettings(JSON.stringify({ mode: 'flash' })).mode).toBe('flash')
    for (const mode of ['gallery', 'Zoom', '', null, 3]) {
      expect(parseSettings(JSON.stringify({ mode })).mode).toBe('full')
    }
  })

  it('only accepts round sizes 10, 20 and "all"', () => {
    for (const roundSize of [5, 15, '20', 'Alle', null, 0]) {
      expect(parseSettings(JSON.stringify({ roundSize })).roundSize).toBe(10)
    }
  })

  it('normalises the flash time, including "1,5" strings', () => {
    expect(parseSettings(JSON.stringify({ flashSeconds: '1,5' })).flashSeconds).toBe(1.5)
    expect(parseSettings(JSON.stringify({ flashSeconds: 25 })).flashSeconds).toBe(10)
    expect(parseSettings(JSON.stringify({ flashSeconds: 'soon' })).flashSeconds).toBe(2)
  })

  it.each(['{broken', '"text"', '42', 'null', '[]', JSON.stringify({ askColour: 'yes' })])('falls back to defaults for %s', (json) => {
    expect(parseSettings(json)).toEqual(DEFAULT_SETTINGS)
  })
})
