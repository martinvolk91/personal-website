import type { AnswerResult, CarClass } from '../types'
import { classLabel } from './catalogue'

export interface Tally {
  asked: number
  correct: number
}

/** Lifetime statistics, stored in localStorage. */
export interface Stats {
  version: 1
  total: Tally
  perClass: Record<string, Tally>
  colour: Tally
}

export const STATS_KEY = 'autoquiz.stats.v1'

export function emptyStats(): Stats {
  return { version: 1, total: { asked: 0, correct: 0 }, perClass: {}, colour: { asked: 0, correct: 0 } }
}

const addTally = (t: Tally | undefined, correct: boolean): Tally => ({
  asked: (t?.asked ?? 0) + 1,
  correct: (t?.correct ?? 0) + (correct ? 1 : 0),
})

/** Returns new stats with one round's answers added (does not mutate). */
export function addResults(stats: Stats, results: readonly AnswerResult[]): Stats {
  const next: Stats = {
    version: 1,
    total: { ...stats.total },
    perClass: { ...stats.perClass },
    colour: { ...stats.colour },
  }
  for (const r of results) {
    next.total = addTally(next.total, r.correct)
    next.perClass[r.classId] = addTally(next.perClass[r.classId], r.correct)
    if (r.colourAsked) next.colour = addTally(next.colour, !!r.colourCorrect)
  }
  return next
}

/** Share of correct answers in 0–1, or null if nothing was asked. */
export function accuracy(t: Tally): number | null {
  return t.asked > 0 ? t.correct / t.asked : null
}

export interface ClassRow {
  classId: string
  label: string
  years?: string
  asked: number
  correct: number
  accuracy: number | null
}

/**
 * Per-class rows for display: classes that were asked, worst accuracy first
 * (then most asked, then label). Classes not in `classes` (removed from the
 * catalogue) are skipped.
 */
export function classRows(perClass: Record<string, Tally>, classes: readonly CarClass[]): ClassRow[] {
  const rows: ClassRow[] = []
  for (const c of classes) {
    const t = perClass[c.id]
    if (!t || t.asked === 0) continue
    rows.push({ classId: c.id, label: classLabel(c), years: c.years, asked: t.asked, correct: t.correct, accuracy: accuracy(t) })
  }
  return rows.sort(
    (a, b) => (a.accuracy ?? 0) - (b.accuracy ?? 0) || b.asked - a.asked || a.label.localeCompare(b.label, 'de'),
  )
}

/** Tallies for one round: total, per class and colour. */
export function roundTallies(results: readonly AnswerResult[]): Stats {
  return addResults(emptyStats(), results)
}

function isTally(v: unknown): v is Tally {
  const t = v as Tally
  return (
    !!t &&
    typeof t === 'object' &&
    Number.isFinite(t.asked) &&
    Number.isFinite(t.correct) &&
    t.asked >= 0 &&
    t.correct >= 0 &&
    t.correct <= t.asked
  )
}

/** Parses stored stats, tolerating missing or corrupt data. */
export function parseStats(json: string | null): Stats {
  if (!json) return emptyStats()
  try {
    const v = JSON.parse(json) as Partial<Stats>
    if (!v || v.version !== 1 || !isTally(v.total)) return emptyStats()
    const perClass: Record<string, Tally> = {}
    for (const [k, t] of Object.entries(v.perClass ?? {})) if (isTally(t)) perClass[k] = { asked: t.asked, correct: t.correct }
    return {
      version: 1,
      total: { asked: v.total.asked, correct: v.total.correct },
      perClass,
      colour: isTally(v.colour) ? { asked: v.colour.asked, correct: v.colour.correct } : { asked: 0, correct: 0 },
    }
  } catch {
    return emptyStats()
  }
}
