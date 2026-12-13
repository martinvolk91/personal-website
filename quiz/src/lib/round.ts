import type { Catalogue, Mode, Question, RoundSize } from '../types'
import { makeOptions } from './options'
import { type Rng, defaultRng } from './random'
import { roundLength, selectImages } from './selection'
import { pickDetail, zoomStages } from './zoom'

export const ZOOM_POINTS = [4, 3, 2, 1] as const
export const ZOOM_MAX_POINTS = ZOOM_POINTS[0]

/** Points for a right answer at zoom stage 0–3. */
export function zoomPoints(stage: number): number {
  return ZOOM_POINTS[stage] ?? 0
}

export function buildRound(cat: Catalogue, mode: Mode, size: RoundSize, rng: Rng = defaultRng): Question[] {
  const images = selectImages(cat.images, roundLength(size, cat.images.length), rng)
  return images.map((image) => ({
    image,
    options: makeOptions(image.class_id, cat.classes, rng),
    zoom: mode === 'zoom' ? zoomStages(pickDetail(image, rng).box) : undefined,
  }))
}

const percentFormat = new Intl.NumberFormat('de-AT', { style: 'percent', maximumFractionDigits: 0 })

/** "78 %" (Austrian German formatting); "–" if null. */
export function formatPercent(share: number | null): string {
  return share === null ? '–' : percentFormat.format(share)
}

/** "2 s", "0,5 s" */
export function formatSeconds(s: number): string {
  return `${new Intl.NumberFormat('de-AT', { maximumFractionDigits: 1 }).format(s)} s`
}
