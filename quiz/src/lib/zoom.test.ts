import { describe, expect, it } from 'vitest'
import type { Box, Detail } from '../types'
import { seededRng } from './random'
import { seeds } from './testFixtures'
import {
  FULL_BOX,
  VIEW_GUESSES,
  ZOOM_MIN_SIZE,
  ZOOM_STAGE_T,
  boxTransform,
  boxWithin,
  fallbackDetail,
  lerpBox,
  pickDetail,
  zoomStages,
  zoomStartBox,
} from './zoom'

const EPS = 1e-9
const width = (b: Box) => b[2] - b[0]
const height = (b: Box) => b[3] - b[1]
const isValid = (b: Box) => b[0] >= 0 && b[1] >= 0 && b[2] <= 1 && b[3] <= 1 && b[0] < b[2] && b[1] < b[3]
const contains = (outer: Box, inner: Box) =>
  outer[0] <= inner[0] + EPS && outer[1] <= inner[1] + EPS && outer[2] >= inner[2] - EPS && outer[3] >= inner[3] - EPS

function expectBox(actual: Box, expected: Box) {
  actual.forEach((v, i) => expect(v, `index ${i} of [${actual.join(', ')}]`).toBeCloseTo(expected[i] as number, 9))
}

/** Random valid detail boxes inside the image. */
function randomBoxes(n: number, seed: number): Box[] {
  const rng = seededRng(seed)
  return Array.from({ length: n }, () => {
    const x1 = rng() * 0.95
    const y1 = rng() * 0.95
    return [x1, y1, x1 + 0.01 + rng() * (0.99 - x1), y1 + 0.01 + rng() * (0.99 - y1)] as Box
  })
}

describe('zoomStartBox', () => {
  it('pads by 35 % per side and makes the box square (= image aspect ratio)', () => {
    // 0.2 × 0.1 detail around (0.5, 0.45): 0.2 * 1.7 = 0.34 on both axes.
    expectBox(zoomStartBox([0.4, 0.4, 0.6, 0.5]), [0.33, 0.28, 0.67, 0.62])
  })

  it('enforces the minimum size of 0.25', () => {
    expectBox(zoomStartBox([0.45, 0.45, 0.55, 0.55]), [0.375, 0.375, 0.625, 0.625])
  })

  it('shifts the box back inside the image at the edges', () => {
    expectBox(zoomStartBox([0.9, 0, 1, 0.1]), [0.75, 0, 1, 0.25])
    expectBox(zoomStartBox([0, 0.85, 0.2, 0.95]), [0, 0.66, 0.34, 1])
  })

  it('never gets bigger than the whole image', () => {
    expect(zoomStartBox([0, 0.1, 0.9, 0.95])).toEqual(FULL_BOX)
  })

  it('always yields a valid square inside the image that contains the detail', () => {
    for (const detail of randomBoxes(500, 11)) {
      const b = zoomStartBox(detail)
      expect(isValid(b), `[${b.join(', ')}]`).toBe(true)
      expect(width(b)).toBeCloseTo(height(b), 12)
      expect(width(b)).toBeGreaterThanOrEqual(ZOOM_MIN_SIZE - EPS)
      expect(contains(b, detail), `[${b.join(', ')}] contains [${detail.join(', ')}]`).toBe(true)
    }
  })
})

describe('lerpBox and zoomStages', () => {
  it('interpolates linearly between two boxes', () => {
    const a: Box = [0.2, 0.4, 0.6, 0.8]
    expect(lerpBox(a, FULL_BOX, 0)).toEqual(a)
    expect(lerpBox(a, FULL_BOX, 1)).toEqual(FULL_BOX)
    expectBox(lerpBox(a, FULL_BOX, 0.5), [0.1, 0.2, 0.8, 0.9])
  })

  it('has four stages at t = 0, 0.4, 0.72, 1 from the start box to the full photo', () => {
    expect(ZOOM_STAGE_T).toEqual([0, 0.4, 0.72, 1])
    const detail: Box = [0.6, 0.5, 0.7, 0.6]
    const stages = zoomStages(detail)
    expect(stages).toHaveLength(4)
    expect(stages[0]).toEqual(zoomStartBox(detail))
    expectBox(stages[1] as Box, lerpBox(zoomStartBox(detail), FULL_BOX, 0.4))
    expect(stages[3]).toEqual(FULL_BOX)
  })

  it('grows monotonically, each stage containing the previous one', () => {
    for (const detail of randomBoxes(200, 12)) {
      const stages = zoomStages(detail)
      expect(stages[3], 'last stage is exactly the full photo').toEqual(FULL_BOX)
      for (let i = 1; i < stages.length; i++) {
        const prev = stages[i - 1] as Box
        const cur = stages[i] as Box
        expect(isValid(cur)).toBe(true)
        expect(width(cur)).toBeCloseTo(height(cur), 12)
        if (width(prev) < 1) expect(width(cur)).toBeGreaterThan(width(prev))
        expect(contains(cur, prev)).toBe(true)
      }
    }
  })
})

describe('boxTransform', () => {
  it('is the identity for the full photo', () => {
    expect(boxTransform(FULL_BOX)).toBe('scale(1) translate(0%, 0%)')
  })

  it('scales by 1 / width and moves the box corner to the origin', () => {
    expect(boxTransform([0.25, 0.5, 0.75, 1])).toBe('scale(2) translate(-25%, -50%)')
    expect(boxTransform([0.1, 0.2, 0.4, 0.5])).toBe('scale(3.3333) translate(-10%, -20%)')
  })

  it('never prints "-0"', () => {
    expect(boxTransform([1e-9, 0, 0.5, 0.5])).toBe('scale(2) translate(0%, 0%)')
    expect(boxTransform([-0, -0, 1, 1])).not.toContain('-0')
  })
})

describe('boxWithin', () => {
  it('maps a box relative to an outer box into image coordinates', () => {
    const outer: Box = [0.2, 0.1, 0.6, 0.9]
    expect(boxWithin(outer, FULL_BOX)).toEqual(outer)
    expectBox(boxWithin(outer, [0.5, 0.5, 1, 1]), [0.4, 0.5, 0.6, 0.9])
  })
})

describe('fallbackDetail', () => {
  const carBox: Box = [0.1, 0.2, 0.9, 0.8]

  it('has only valid guess boxes', () => {
    for (const { boxes } of Object.values(VIEW_GUESSES)) for (const b of boxes) expect(isValid(b), `[${b.join(', ')}]`).toBe(true)
  })

  it.each([
    ['front', 'headlight'],
    ['front34', 'headlight'],
    ['rear', 'taillight'],
    ['rear34', 'taillight'],
    ['side', 'wheel'],
  ])('guesses a %s detail as %s inside car_box', (view, kind) => {
    for (const s of seeds(20)) {
      const d = fallbackDetail(view, carBox, seededRng(s))
      expect(d.kind).toBe(kind)
      expect(d.source).toBe('heuristic')
      expect(isValid(d.box)).toBe(true)
      expect(contains(carBox, d.box)).toBe(true)
    }
  })

  it('uses every guess of a view across seeds', () => {
    const lefts = new Set(seeds(50).map((s) => fallbackDetail('front', carBox, seededRng(s)).box[0]))
    expect(lefts.size).toBe(2)
  })

  it('falls back to a central box for unknown views', () => {
    const d = fallbackDetail('top', carBox, seededRng(1))
    expectBox(d.box, [0.38, 0.41, 0.62, 0.59])
    expect(d.kind).toBe('car')
  })

  it('uses the whole image without car_box', () => {
    for (const carBoxMissing of [null, undefined]) {
      expectBox(fallbackDetail('top', carBoxMissing, seededRng(1)).box, [0.35, 0.35, 0.65, 0.65])
      const d = fallbackDetail('side', carBoxMissing, seededRng(1))
      expect(d.box).toEqual(VIEW_GUESSES.side?.boxes[0])
    }
  })
})

describe('pickDetail', () => {
  const detail = (kind: string, x: number): Detail => ({ kind, box: [x, 0.4, x + 0.1, 0.5], source: 'detector' })

  it('picks only the first or second detail, both across seeds', () => {
    const details = [detail('headlight', 0.1), detail('grille', 0.4), detail('wheel', 0.7), detail('taillight', 0.8)]
    const kinds = new Set(seeds(100).map((s) => pickDetail({ view: 'front', car_box: null, details }, seededRng(s)).kind))
    expect(kinds).toEqual(new Set(['headlight', 'grille']))
  })

  it('picks the only detail if there is one', () => {
    const only = detail('grille', 0.4)
    for (const s of seeds(10)) expect(pickDetail({ view: 'side', car_box: null, details: [only] }, seededRng(s))).toBe(only)
  })

  it('falls back to the view guess without details', () => {
    const carBox: Box = [0.2, 0.3, 0.8, 0.9]
    for (const details of [null, undefined, []]) {
      const d = pickDetail({ view: 'rear', car_box: carBox, details }, seededRng(2))
      expect(d.kind).toBe('taillight')
      expect(contains(carBox, d.box)).toBe(true)
    }
  })
})
