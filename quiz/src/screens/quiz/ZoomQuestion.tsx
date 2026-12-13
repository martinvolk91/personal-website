import { useEffect, useState } from 'react'
import { Feedback } from '../../components/Feedback'
import { OptionList, type OptionState } from '../../components/OptionList'
import { ImageFailed, PhotoFrame, Spinner } from '../../components/PhotoFrame'
import { type ImageStatus, Picture } from '../../components/Picture'
import { useKeyboard } from '../../hooks'
import { ZOOM_POINTS, zoomPoints } from '../../lib/round'
import { FULL_BOX, boxTransform } from '../../lib/zoom'
import type { Box, CarClass } from '../../types'
import { type QuestionProps, ZOOM_SPEC, optionClasses, prefersReducedMotion } from './common'

const LAST_STAGE = ZOOM_POINTS.length - 1
/** Matches the CSS transition on .zoom-photo. */
const ZOOM_MS = 600

/**
 * "Detail-Zoom": starts on a detail; every wrong answer zooms out one stage.
 * Right at stage 0/1/2/3 gives 4/3/2/1 points. Wrong at the full photo, or
 * when only the right answer is left, reveals it with 0 points.
 */
export function ZoomQuestion({ question, catalogue, classes, isLast, onAnswered, onNext, onSkip }: QuestionProps) {
  const { image } = question
  const boxes: Box[] = question.zoom ?? [FULL_BOX]
  const [status, setStatus] = useState<ImageStatus>('loading')
  const [stage, setStage] = useState(0)
  const [wrong, setWrong] = useState<string[]>([])
  const [result, setResult] = useState<{ correct: boolean; points: number } | null>(null)
  const [showFeedback, setShowFeedback] = useState(false)
  const options = optionClasses(question, classes)
  const correctClass = classes.get(image.class_id) as CarClass
  const lastStage = Math.min(LAST_STAGE, boxes.length - 1)

  // After the final answer, let the zoom-out animation finish before the feedback.
  useEffect(() => {
    if (!result) return
    const id = window.setTimeout(() => setShowFeedback(true), prefersReducedMotion() ? 0 : ZOOM_MS + 50)
    return () => window.clearTimeout(id)
  }, [result])

  const finish = (correct: boolean, points: number, picks: string[]) => {
    setResult({ correct, points })
    setStage(lastStage)
    onAnswered({ imageId: image.id, classId: image.class_id, picked: picks, correct, points })
  }

  const pick = (id: string) => {
    if (result || status !== 'ready' || wrong.includes(id)) return
    if (id === image.class_id) {
      finish(true, zoomPoints(stage), [...wrong, id])
      return
    }
    const nextWrong = [...wrong, id]
    setWrong(nextWrong)
    const distractorsLeft = options.some((o) => o.id !== image.class_id && !nextWrong.includes(o.id))
    if (stage >= lastStage || !distractorsLeft) finish(false, 0, nextWrong)
    else setStage(stage + 1)
  }

  useKeyboard({
    onDigit: (i) => {
      const o = options[i]
      if (o) pick(o.id)
    },
    onPrimary: () => showFeedback && onNext(),
  })

  const states: Record<string, OptionState> = {}
  for (const id of wrong) states[id] = 'wrong'
  if (result) states[image.class_id] = 'right'

  const box = boxes[Math.min(stage, boxes.length - 1)] ?? FULL_BOX
  const possible = zoomPoints(stage)

  return (
    <>
      <PhotoFrame
        image={image}
        phase={result ? 'done' : `stage-${stage}`}
        className="frame-zoom"
        overlay={status === 'loading' ? <Spinner /> : status === 'error' ? <ImageFailed onSkip={onSkip} /> : null}
      >
        <Picture
          image={image}
          spec={ZOOM_SPEC}
          alt={result ? 'Foto des gesuchten Autos' : 'Ausschnitt des gesuchten Autos'}
          imgClassName="photo zoom-photo"
          imgStyle={{ transform: boxTransform(box) }}
          onStatus={setStatus}
          draggable={false}
        />
      </PhotoFrame>
      {showFeedback && result ? (
        <Feedback
          image={image}
          correctClass={correctClass}
          correct={result.correct}
          wrongPicks={options.filter((o) => wrong.includes(o.id))}
          colours={catalogue.colours}
          points={result.points}
          isLast={isLast}
          onNext={onNext}
        />
      ) : (
        <>
          <div className="zoom-stage">
            <ol className="stage-dots" aria-hidden="true">
              {ZOOM_POINTS.map((_, i) => (
                <li key={i} className={i < stage ? 'done' : i === stage ? 'current' : ''} />
              ))}
            </ol>
            <span>
              {result
                ? result.correct
                  ? 'Richtig!'
                  : 'Aufgelöst'
                : `Stufe ${stage + 1} von ${lastStage + 1} · ${possible === 1 ? '1 Punkt' : `${possible} Punkte`} möglich`}
            </span>
          </div>
          <h2 className="step-title">Welches Modell ist das?</h2>
          <OptionList
            options={options}
            states={states}
            onPick={pick}
            disabled={(id) => wrong.includes(id)}
            allDisabled={status !== 'ready' || !!result}
          />
        </>
      )}
    </>
  )
}
