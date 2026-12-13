import { useEffect, useRef } from 'react'
import { classLabel } from '../lib/catalogue'
import type { CarClass, CatalogueImage } from '../types'
import { Swatch } from './ColourPicker'
import { Credit } from './Credit'

interface FeedbackProps {
  image: CatalogueImage
  correctClass: CarClass
  correct: boolean
  colours: Record<string, string>
  /** Colour step result, if the colour was asked. */
  colourResult?: { picked: string; correct: boolean }
  /** Wrong answers given, in order. */
  wrongPicks: CarClass[]
  /** Zoom mode. */
  points?: number
  isLast: boolean
  onNext: () => void
}

const pointsText = (n: number) => (n === 1 ? '1 Punkt' : `${n} Punkte`)

export function Feedback({ image, correctClass, correct, colours, colourResult, wrongPicks, points, isLast, onNext }: FeedbackProps) {
  const next = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    next.current?.focus({ preventScroll: true })
  }, [])
  const label = classLabel(correctClass)
  const colourName = colours[image.colour] ?? image.colour
  return (
    <section className={`feedback ${correct ? 'feedback-right' : 'feedback-wrong'}`} aria-live="polite">
      <h2 className="feedback-title">
        <span className="feedback-icon" aria-hidden="true">
          {correct ? '✓' : '✕'}
        </span>
        {correct ? 'Richtig!' : 'Leider falsch – richtig ist:'}
        {points !== undefined && <span className="feedback-points">{correct ? `+${pointsText(points)}` : pointsText(0)}</span>}
      </h2>
      <p className="feedback-model">
        <strong>{label}</strong>
        {correctClass.years && <span className="muted"> · {correctClass.years}</span>}
      </p>
      {!correct && wrongPicks.length > 0 && (
        <p className="feedback-picked muted">
          {wrongPicks.length === 1 ? 'Deine Antwort' : 'Deine Tipps'}: {wrongPicks.map(classLabel).join(', ')}
        </p>
      )}
      <p className="feedback-colour">
        <Swatch code={image.colour} small />
        {colourResult ? (
          colourResult.correct ? (
            <span>
              Farbe richtig: <strong>{colourName}</strong>
            </span>
          ) : (
            <span>
              Farbe leider falsch – richtig ist: <strong>{colourName}</strong>{' '}
              <span className="muted">(deine Antwort: {colours[colourResult.picked] ?? colourResult.picked})</span>
            </span>
          )
        ) : (
          <span>
            Farbe: <strong>{colourName}</strong>
          </span>
        )}
      </p>
      <Credit credit={image.credit} />
      <button ref={next} type="button" className="button button-primary button-next" onClick={onNext}>
        {isLast ? 'Zur Auswertung' : 'Weiter'}
      </button>
    </section>
  )
}
