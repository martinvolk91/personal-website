import type { CarClass } from '../types'
import { type Rng, defaultRng, shuffle, weightedSample } from './random'

export const MAX_OPTIONS = 4

/** Relative weight of a distractor: same make and model > same make > other. */
export function distractorWeight(correct: CarClass, other: CarClass): number {
  const sameMake = correct.make.trim().toLowerCase() === other.make.trim().toLowerCase()
  if (!sameMake) return 1
  const sameModel = correct.model.trim().toLowerCase() === other.model.trim().toLowerCase()
  return sameModel ? 4 : 3
}

/**
 * The correct class plus up to MAX_OPTIONS - 1 distractors (fewer if there
 * are fewer classes), shuffled. Distractors of the same make are more likely,
 * not exclusive, so this keeps working as the catalogue grows.
 * Returns class ids.
 */
export function makeOptions(correctId: string, classes: readonly CarClass[], rng: Rng = defaultRng, max = MAX_OPTIONS): string[] {
  const correct = classes.find((c) => c.id === correctId)
  if (!correct) throw new Error(`unknown class ${correctId}`)
  const others = classes.filter((c) => c.id !== correctId)
  const distractors = weightedSample(others, (o) => distractorWeight(correct, o), Math.max(0, max - 1), rng)
  return shuffle([correctId, ...distractors.map((d) => d.id)], rng)
}
