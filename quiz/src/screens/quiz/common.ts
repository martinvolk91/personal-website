import type { PictureSpec } from '../../components/Picture'
import type { ClassMap } from '../../lib/catalogue'
import type { Settings } from '../../lib/settings'
import type { AnswerResult, CarClass, Catalogue, Mode, Question } from '../../types'

export interface QuestionProps {
  question: Question
  catalogue: Catalogue
  classes: ClassMap
  settings: Settings
  isFirst: boolean
  isLast: boolean
  /** Called once per question when the answer is final. */
  onAnswered: (result: AnswerResult) => void
  onNext: () => void
  /** The photo could not be loaded: skip without scoring. */
  onSkip: () => void
}

/** Full and flash mode: responsive renditions; the frame is at most the content column wide. */
export const RESPONSIVE_SPEC: PictureSpec = { sizes: '(min-width: 800px) 728px, calc(100vw - 32px)' }
/** Zoom mode: always the largest rendition (normally 1280 px), since it is shown magnified. */
export const ZOOM_SPEC: PictureSpec = { sizes: '100vw', widestOnly: true }

export function specForMode(mode: Mode): PictureSpec {
  return mode === 'zoom' ? ZOOM_SPEC : RESPONSIVE_SPEC
}

export function optionClasses(question: Question, classes: ClassMap): CarClass[] {
  return question.options.map((id) => classes.get(id)).filter((c): c is CarClass => !!c)
}

export const MODE_TITLES: Record<Mode, string> = {
  full: 'Ganzes Bild',
  flash: 'Kurz gezeigt',
  zoom: 'Detail-Zoom',
}

export const prefersReducedMotion = () =>
  typeof window !== 'undefined' && window.matchMedia?.('(prefers-reduced-motion: reduce)').matches
