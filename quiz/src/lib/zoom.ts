import type { Box, CatalogueImage, Detail } from '../types'
import { type Rng, defaultRng, randomInt } from './random'

/** Interpolation from the detail box (t = 0) to the full photo (t = 1), one per stage. */
export const ZOOM_STAGE_T = [0, 0.4, 0.72, 1] as const
export const ZOOM_PAD = 0.35
export const ZOOM_MIN_SIZE = 0.25
export const FULL_BOX: Box = [0, 0, 1, 1]

const clamp = (v: number, lo: number, hi: number) => Math.min(hi, Math.max(lo, v))

/**
 * Turns a detail box into the first zoom view: pad it by `pad` of its size on
 * each side, expand it to the image's aspect ratio, enforce a minimum width
 * and clamp it inside the image.
 *
 * All boxes are normalised to the image (0–1 on both axes), so a box with the
 * image's aspect ratio is one with equal normalised width and height.
 */
export function zoomStartBox(detail: Box, pad = ZOOM_PAD, minSize = ZOOM_MIN_SIZE): Box {
  const [x1, y1, x2, y2] = detail
  const w = Math.max(0, x2 - x1)
  const h = Math.max(0, y2 - y1)
  const cx = (x1 + x2) / 2
  const cy = (y1 + y2) / 2
  const size = clamp(Math.max(w * (1 + 2 * pad), h * (1 + 2 * pad), minSize), 0, 1)
  const left = clamp(cx - size / 2, 0, 1 - size)
  const top = clamp(cy - size / 2, 0, 1 - size)
  return [left, top, left + size, top + size]
}

export function lerpBox(a: Box, b: Box, t: number): Box {
  return [0, 1, 2, 3].map((i) => (a[i] as number) + ((b[i] as number) - (a[i] as number)) * t) as Box
}

/** The four stage boxes: detail, two in-between, full photo. */
export function zoomStages(detail: Box, ts: readonly number[] = ZOOM_STAGE_T): Box[] {
  const start = zoomStartBox(detail)
  return ts.map((t) => lerpBox(start, FULL_BOX, t))
}

/**
 * Where a detail probably is, relative to the car box (0–1 inside car_box),
 * per view. Guesses for when the catalogue has no `details` yet. Most
 * three-quarter and side photos show the car facing right, so the front is
 * on the right; the rear34 taillight side is about 50/50.
 */
export const VIEW_GUESSES: Record<string, { kind: string; boxes: Box[] }> = {
  front: { kind: 'headlight', boxes: [[0.06, 0.45, 0.32, 0.6], [0.68, 0.45, 0.94, 0.6]] },
  front34: { kind: 'headlight', boxes: [[0.52, 0.48, 0.74, 0.64]] },
  rear: { kind: 'taillight', boxes: [[0.05, 0.34, 0.3, 0.5], [0.7, 0.34, 0.95, 0.5]] },
  rear34: { kind: 'taillight', boxes: [[0.3, 0.34, 0.52, 0.52], [0.58, 0.34, 0.8, 0.52]] },
  side: { kind: 'wheel', boxes: [[0.72, 0.55, 0.93, 1]] },
}
const DEFAULT_GUESS: Box = [0.35, 0.35, 0.65, 0.65]

/** Maps a box given relative to `outer` into image coordinates. */
export function boxWithin(outer: Box, rel: Box): Box {
  const w = outer[2] - outer[0]
  const h = outer[3] - outer[1]
  return [outer[0] + rel[0] * w, outer[1] + rel[1] * h, outer[0] + rel[2] * w, outer[1] + rel[3] * h]
}

/** View-based guess inside car_box (or the whole image if there is none). */
export function fallbackDetail(view: string, carBox: Box | null | undefined, rng: Rng = defaultRng): Detail {
  const guess = VIEW_GUESSES[view]
  const rel = guess ? (guess.boxes[randomInt(guess.boxes.length, rng)] as Box) : DEFAULT_GUESS
  return { kind: guess?.kind ?? 'car', box: boxWithin(carBox ?? FULL_BOX, rel), source: 'heuristic' }
}

/**
 * The detail to start from: one of the top two `details` (best first) for
 * variety, else the view-based fallback.
 */
export function pickDetail(img: Pick<CatalogueImage, 'view' | 'car_box' | 'details'>, rng: Rng = defaultRng): Detail {
  const details = img.details ?? []
  if (details.length > 0) {
    const top = details.slice(0, 2)
    return top[randomInt(top.length, rng)] as Detail
  }
  return fallbackDetail(img.view, img.car_box, rng)
}

/**
 * CSS transform that shows `box` of the image filling its container
 * (transform-origin 0 0; translate percentages refer to the image's size).
 */
export function boxTransform(box: Box): string {
  const size = Math.max(1e-6, box[2] - box[0])
  const scale = 1 / size
  const tx = -box[0] * 100
  const ty = -box[1] * 100
  return `scale(${round(scale)}) translate(${round(tx)}%, ${round(ty)}%)`
}

const round = (n: number) => Math.round(n * 10000) / 10000 + 0
