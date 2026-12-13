import type { Box, CarClass, Catalogue, CatalogueImage, Detail } from '../types'

export const VIEW_NAMES: Record<string, string> = {
  front: 'Front',
  front34: 'Schräg vorne',
  side: 'Seite',
  rear34: 'Schräg hinten',
  rear: 'Heck',
}

export function viewName(view: string): string {
  return VIEW_NAMES[view] ?? view
}

/** "Volkswagen Golf VII", "Škoda Octavia IV", "BMW 3er G20/G21" */
export function classLabel(c: Pick<CarClass, 'make' | 'model' | 'generation'>): string {
  return [c.make, c.model, c.generation]
    .map((s) => (s ?? '').trim())
    .filter(Boolean)
    .join(' ')
}

/** Swatch CSS for the Austrian registration colour codes; unknown codes get a neutral grey. */
export const COLOUR_SWATCHES: Record<string, string> = {
  WEI: '#f7f7f5',
  GEL: 'linear-gradient(135deg, #f2d33c 0 33%, #e3cfa2 33% 66%, #c9a440 66%)',
  ORA: '#f0821e',
  ROT: '#c8231f',
  VIO: '#7d3fa6',
  BLA: '#2355c4',
  GRU: '#2f7d32',
  GRA: 'linear-gradient(135deg, #7d848c 0 50%, #c9ced4 50%)',
  BRA: '#6e4a2c',
  SCH: '#111214',
  BUN: 'repeating-linear-gradient(135deg, #c8231f 0 6px, #f2d33c 6px 12px, #2355c4 12px 18px, #2f7d32 18px 24px)',
}

export function colourSwatch(code: string): string {
  return COLOUR_SWATCHES[code] ?? '#888'
}

export class CatalogueError extends Error {}

function isBox(v: unknown): v is Box {
  return (
    Array.isArray(v) &&
    v.length === 4 &&
    v.every((n) => typeof n === 'number' && Number.isFinite(n)) &&
    (v[0] as number) < (v[2] as number) &&
    (v[1] as number) < (v[3] as number)
  )
}

function clampBox(b: Box): Box {
  const c = (n: number) => Math.min(1, Math.max(0, n))
  return [c(b[0]), c(b[1]), c(b[2]), c(b[3])]
}

/** Valid, clamped box or null. */
export function sanitizeBox(v: unknown): Box | null {
  if (!isBox(v)) return null
  const b = clampBox(v)
  return b[0] < b[2] && b[1] < b[3] ? b : null
}

function sanitizeDetails(v: unknown): Detail[] | null {
  if (!Array.isArray(v)) return null
  const out: Detail[] = []
  for (const d of v) {
    if (!d || typeof d !== 'object') continue
    const box = sanitizeBox((d as Detail).box)
    if (!box) continue
    out.push({ ...(d as Detail), box })
  }
  return out.length ? out : null
}

function hasFiles(img: CatalogueImage): boolean {
  return (
    !!img.files &&
    typeof img.files === 'object' &&
    Object.values(img.files).some((byWidth) => byWidth && Object.keys(byWidth).length > 0)
  )
}

/**
 * Checks the parts of the catalogue the app relies on and drops images it
 * can't use (unknown class, no files). Throws CatalogueError if unusable.
 */
export function normaliseCatalogue(raw: unknown): Catalogue {
  if (!raw || typeof raw !== 'object') throw new CatalogueError('Katalog ist kein JSON-Objekt')
  const c = raw as Partial<Catalogue>
  if (!Array.isArray(c.classes) || !Array.isArray(c.images)) throw new CatalogueError('Katalog hat keine Klassen oder Bilder')
  const classes = c.classes.filter((k): k is CarClass => !!k && typeof k.id === 'string' && typeof k.make === 'string' && typeof k.model === 'string')
  const classIds = new Set(classes.map((k) => k.id))
  const images: CatalogueImage[] = []
  for (const img of c.images as CatalogueImage[]) {
    if (!img || typeof img.id !== 'string' || !classIds.has(img.class_id) || !hasFiles(img)) continue
    if (!(img.width > 0 && img.height > 0)) continue
    images.push({ ...img, car_box: sanitizeBox(img.car_box), details: sanitizeDetails(img.details) })
  }
  const used = new Set(images.map((i) => i.class_id))
  const usedClasses = classes.filter((k) => used.has(k.id))
  if (usedClasses.length < 2 || images.length === 0) throw new CatalogueError('Katalog enthält zu wenige Bilder')
  return {
    version: typeof c.version === 'number' ? c.version : 1,
    generated_at: c.generated_at,
    content_hash: c.content_hash,
    schema: c.schema,
    classes: usedClasses,
    colours: c.colours && typeof c.colours === 'object' ? c.colours : {},
    views: Array.isArray(c.views) ? c.views : Object.keys(VIEW_NAMES),
    images,
  }
}

export interface Rendition {
  width: number
  url: string
}

/** Renditions of one format, widest first, with URLs resolved against base. */
export function renditions(img: CatalogueImage, format: string, base: string): Rendition[] {
  const byWidth = img.files[format] ?? {}
  return Object.entries(byWidth)
    .map(([w, rel]) => ({ width: Number(w), url: resolveUrl(rel, base) }))
    .filter((r) => r.width > 0 && !!r.url)
    .sort((a, b) => b.width - a.width)
}

/** Resolves a catalogue-relative path against the catalogue URL (absolute or root-relative). */
export function resolveUrl(rel: string, base: string): string {
  if (!rel) return ''
  const origin = 'http://x.invalid'
  const abs = new URL(rel, new URL(base, origin))
  return abs.origin === origin ? abs.pathname + abs.search : abs.href
}

export type ClassMap = Map<string, CarClass>

export function classMap(cat: Catalogue): ClassMap {
  return new Map(cat.classes.map((c) => [c.id, c]))
}
