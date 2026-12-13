// Small synthetic catalogue data for the unit tests (no dependency on the real export).
import type { CarClass, Catalogue, CatalogueImage } from '../types'

/** The five classes of the first real catalogue. */
export const CLASSES: CarClass[] = [
  { id: 'vw-golf-7', make: 'Volkswagen', model: 'Golf', generation: 'VII', years: '2012–2020' },
  { id: 'vw-golf-8', make: 'Volkswagen', model: 'Golf', generation: 'VIII', years: 'seit 2019' },
  { id: 'vw-polo-6', make: 'Volkswagen', model: 'Polo', generation: 'VI', years: 'seit 2017' },
  { id: 'skoda-octavia-4', make: 'Škoda', model: 'Octavia', generation: 'IV', years: 'seit 2019' },
  { id: 'bmw-3-g20', make: 'BMW', model: '3er', generation: 'G20/G21', years: 'seit 2018' },
]

export function makeClass(id: string, make: string, model = id, generation?: string): CarClass {
  return { id, make, model, generation }
}

const VIEWS = ['front', 'front34', 'side', 'rear34', 'rear']

export function makeImage(id: string, classId: string, extra: Partial<CatalogueImage> = {}): CatalogueImage {
  return {
    id,
    class_id: classId,
    view: 'front',
    colour: 'GRA',
    width: 1280,
    height: 960,
    files: { avif: { '1280': `img/${id}-1280.avif`, '640': `img/${id}-640.avif` } },
    credit: { author: 'Test', license: 'CC0' },
    ...extra,
  }
}

/** `counts[classId]` images per class, ids "<classId>#<n>", views cycling. */
export function makeImages(counts: Record<string, number>): CatalogueImage[] {
  return Object.entries(counts).flatMap(([classId, n]) =>
    Array.from({ length: n }, (_, i) => makeImage(`${classId}#${i}`, classId, { view: VIEWS[i % VIEWS.length] as string })),
  )
}

export function makeCatalogue(classes: CarClass[], counts: Record<string, number>): Catalogue {
  return {
    version: 1,
    classes,
    colours: { GRA: 'Grau / Silber', SCH: 'Schwarz' },
    views: VIEWS,
    images: makeImages(counts),
  }
}

/** Counts how often each value of `key(item)` occurs. */
export function countBy<T>(items: readonly T[], key: (item: T) => string): Record<string, number> {
  const out: Record<string, number> = {}
  for (const item of items) out[key(item)] = (out[key(item)] ?? 0) + 1
  return out
}

export const seeds = (n: number): number[] => Array.from({ length: n }, (_, i) => i + 1)
