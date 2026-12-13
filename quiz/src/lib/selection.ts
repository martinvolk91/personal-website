import type { CatalogueImage, RoundSize } from '../types'
import { type Rng, defaultRng, shuffle } from './random'

function groupByClass(images: readonly CatalogueImage[]): Map<string, CatalogueImage[]> {
  const groups = new Map<string, CatalogueImage[]>()
  for (const img of images) {
    const g = groups.get(img.class_id)
    if (g) g.push(img)
    else groups.set(img.class_id, [img])
  }
  return groups
}

export function roundLength(size: RoundSize, total: number): number {
  return size === 'all' ? total : Math.min(size, total)
}

/**
 * Picks the images for one round, balanced across classes and without repeats.
 *
 * Partial rounds: each question's class is drawn uniformly from the classes
 * that still have unused images, then an unused image of that class. Classes
 * come from a shuffled bag (every class once before any class repeats), so a
 * round of 10 with 5 classes asks each class twice; the same class is not
 * asked twice in a row while another one is available.
 *
 * Whole catalogue (count >= number of images, e.g. "Alle"): every image once.
 * Each class's images are spread evenly over the whole round (stratified
 * random positions), so classes stay interleaved instead of the largest class
 * piling up at the end.
 */
export function selectImages(images: readonly CatalogueImage[], count: number, rng: Rng = defaultRng): CatalogueImage[] {
  if (count <= 0 || images.length === 0) return []
  const groups = groupByClass(images)
  if (count >= images.length) return interleaveAll(groups, rng)

  const pools = new Map<string, CatalogueImage[]>()
  for (const [id, imgs] of groups) pools.set(id, shuffle(imgs, rng))
  const out: CatalogueImage[] = []
  let bag: string[] = []
  let last: string | undefined
  while (out.length < count) {
    if (bag.length === 0) {
      bag = shuffle(
        [...pools.keys()].filter((id) => (pools.get(id)?.length ?? 0) > 0),
        rng,
      )
      if (bag.length === 0) break
      // Avoid a repeat across the bag boundary.
      if (bag.length > 1 && bag[0] === last) {
        const j = 1 + Math.floor(rng() * (bag.length - 1))
        ;[bag[0], bag[j]] = [bag[j] as string, bag[0] as string]
      }
    }
    const id = bag.shift() as string
    const pool = pools.get(id)
    const img = pool?.pop()
    if (!img) continue
    out.push(img)
    last = id
  }
  return out
}

function interleaveAll(groups: Map<string, CatalogueImage[]>, rng: Rng): CatalogueImage[] {
  const keyed: { key: number; img: CatalogueImage }[] = []
  for (const imgs of groups.values()) {
    const shuffled = shuffle(imgs, rng)
    const k = shuffled.length
    shuffled.forEach((img, j) => keyed.push({ key: (j + rng()) / k, img }))
  }
  keyed.sort((a, b) => a.key - b.key)
  return keyed.map((k) => k.img)
}
