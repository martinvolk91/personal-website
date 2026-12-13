// Shape of catalogue.json ("car-catalogue v1"), see its `schema` string.

/** Normalised box [x1, y1, x2, y2] in 0–1 coordinates of the exported image. */
export type Box = [number, number, number, number]

export type DetailKind = 'headlight' | 'taillight' | 'wheel' | 'grille'

export interface Detail {
  kind: DetailKind | string
  box: Box
  score?: number
  source?: 'detector' | 'heuristic' | string
}

export interface CarClass {
  id: string
  make: string
  model: string
  generation?: string
  years?: string
  aliases?: string[]
}

export interface Credit {
  title?: string | null
  author?: string | null
  license?: string | null
  license_url?: string | null
  source_url?: string | null
  modifications?: string | null
}

/** files[format][width] = path relative to catalogue.json */
export type Files = Record<string, Record<string, string>>

export interface CatalogueImage {
  id: string
  class_id: string
  view: string
  colour: string
  width: number
  height: number
  files: Files
  credit: Credit
  /** Optional (added by a later pipeline step): car bounding box. */
  car_box?: Box | null
  /** Optional: detected details, best first. */
  details?: Detail[] | null
}

export interface Catalogue {
  version: number
  generated_at?: string
  content_hash?: string
  schema?: string
  classes: CarClass[]
  colours: Record<string, string>
  views: string[]
  images: CatalogueImage[]
}

export type Mode = 'full' | 'flash' | 'zoom'

export type RoundSize = 10 | 20 | 'all'

export interface Question {
  image: CatalogueImage
  /** Class ids in display order; contains the correct one. */
  options: string[]
  /** Zoom mode: boxes for stages 0–3 (detail … full photo). */
  zoom?: Box[]
}

export interface AnswerResult {
  imageId: string
  classId: string
  /** Class ids picked (zoom mode: all wrong picks, then the right one if found). */
  picked: string[]
  correct: boolean
  /** Zoom mode: 4/3/2/1 for right at stage 0–3, 0 if revealed. */
  points?: number
  colourAsked?: boolean
  colourPicked?: string
  colourCorrect?: boolean
}
