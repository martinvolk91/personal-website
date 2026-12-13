import { type CSSProperties, useEffect, useState } from 'react'
import { ColourPicker } from '../../components/ColourPicker'
import { Feedback } from '../../components/Feedback'
import { OptionList } from '../../components/OptionList'
import { ImageFailed, PhotoFrame, Spinner } from '../../components/PhotoFrame'
import { type ImageStatus, Picture } from '../../components/Picture'
import { useKeyboard } from '../../hooks'
import { formatSeconds } from '../../lib/round'
import type { CarClass } from '../../types'
import { type QuestionProps, RESPONSIVE_SPEC, optionClasses } from './common'

/**
 * ready     first question only: "Bereit?" button
 * countdown 3-2-1 (later questions), starts once the photo is decoded
 * showing   photo visible for exactly flashSeconds
 * hidden    photo masked, model options shown
 * colour    optional colour question
 * feedback  photo shown again with the result
 */
type Phase = 'ready' | 'countdown' | 'showing' | 'hidden' | 'colour' | 'feedback'

const COUNTDOWN_FROM = 3
const COUNTDOWN_TICK_MS = 450

/** "Kurz gezeigt": the photo is visible only briefly, then hidden; optional colour step. */
export function FlashQuestion({ question, catalogue, classes, settings, isFirst, isLast, onAnswered, onNext, onSkip }: QuestionProps) {
  const { image } = question
  const [status, setStatus] = useState<ImageStatus>('loading')
  const [phase, setPhase] = useState<Phase>(isFirst ? 'ready' : 'countdown')
  const [count, setCount] = useState(COUNTDOWN_FROM)
  const [picked, setPicked] = useState<string | null>(null)
  const [colourPicked, setColourPicked] = useState<string | null>(null)
  const options = optionClasses(question, classes)
  const correctClass = classes.get(image.class_id) as CarClass
  const askColour = settings.askColour && image.colour in catalogue.colours
  const durationMs = settings.flashSeconds * 1000

  // Countdown: only once the photo has been decoded.
  useEffect(() => {
    if (phase !== 'countdown' || status !== 'ready') return
    let n = COUNTDOWN_FROM
    const id = window.setInterval(() => {
      n -= 1
      if (n <= 0) {
        window.clearInterval(id)
        setPhase('showing')
      } else setCount(n)
    }, COUNTDOWN_TICK_MS)
    return () => window.clearInterval(id)
  }, [phase, status])

  // Showing: the photo is decoded (phase only starts after status 'ready'); measure
  // from the first frame in which it is visible, then hide it after durationMs.
  useEffect(() => {
    if (phase !== 'showing') return
    let timeout = 0
    const raf = window.requestAnimationFrame(() => {
      timeout = window.setTimeout(() => setPhase('hidden'), durationMs)
    })
    return () => {
      window.cancelAnimationFrame(raf)
      window.clearTimeout(timeout)
    }
  }, [phase, durationMs])

  const start = () => {
    if (phase !== 'ready') return
    // "Bereit?" tapped: show at once if decoded; otherwise the countdown waits for decoding.
    setPhase(status === 'ready' ? 'showing' : 'countdown')
  }

  const finish = (modelId: string, colour: string | null) => {
    onAnswered({
      imageId: image.id,
      classId: image.class_id,
      picked: [modelId],
      correct: modelId === image.class_id,
      colourAsked: askColour,
      colourPicked: colour ?? undefined,
      colourCorrect: askColour ? colour === image.colour : undefined,
    })
    setPhase('feedback')
  }

  const pickModel = (id: string) => {
    if (phase !== 'hidden') return
    setPicked(id)
    if (askColour) setPhase('colour')
    else finish(id, null)
  }

  const pickColour = (code: string) => {
    if (phase !== 'colour' || picked === null) return
    setColourPicked(code)
    finish(picked, code)
  }

  const colourCodes = Object.keys(catalogue.colours)
  useKeyboard({
    onDigit: (i) => {
      if (phase === 'hidden') {
        const o = options[i]
        if (o) pickModel(o.id)
      } else if (phase === 'colour') {
        const c = colourCodes[i]
        if (c) pickColour(c)
      }
    },
    onPrimary: () => {
      if (phase === 'ready') start()
      else if (phase === 'feedback') onNext()
    },
  })

  const photoVisible = phase === 'showing' || phase === 'feedback'
  let overlay = null
  if (status === 'error') overlay = <ImageFailed onSkip={onSkip} />
  else if (phase === 'ready')
    overlay = (
      <div className="mask mask-ready">
        <p className="mask-hint">Das Foto wird {formatSeconds(settings.flashSeconds)} lang gezeigt.</p>
        <button type="button" className="button button-primary button-big" onClick={start} autoFocus>
          Bereit?
        </button>
      </div>
    )
  else if (phase === 'countdown')
    overlay = (
      <div className="mask">{status === 'ready' ? <span className="countdown" key={count}>{count}</span> : <Spinner />}</div>
    )
  else if (phase === 'showing')
    overlay = <div className="flash-timer" style={{ '--flash-duration': `${durationMs}ms` } as CSSProperties} aria-hidden="true" />
  else if (phase !== 'feedback')
    overlay = (
      <div className="mask">
        <p className="mask-hint">Foto ausgeblendet</p>
      </div>
    )

  return (
    <>
      <PhotoFrame image={image} phase={phase} overlay={overlay} className={photoVisible ? '' : 'frame-masked'}>
        <Picture
          image={image}
          spec={RESPONSIVE_SPEC}
          alt={photoVisible ? 'Foto des gesuchten Autos' : ''}
          imgClassName={`photo${photoVisible ? '' : ' photo-hidden'}`}
          onStatus={setStatus}
          draggable={false}
        />
      </PhotoFrame>
      {phase === 'feedback' && picked !== null ? (
        <Feedback
          image={image}
          correctClass={correctClass}
          correct={picked === image.class_id}
          wrongPicks={picked !== image.class_id ? options.filter((o) => o.id === picked) : []}
          colours={catalogue.colours}
          colourResult={askColour && colourPicked ? { picked: colourPicked, correct: colourPicked === image.colour } : undefined}
          isLast={isLast}
          onNext={onNext}
        />
      ) : phase === 'colour' ? (
        <ColourPicker colours={catalogue.colours} onPick={pickColour} />
      ) : phase === 'hidden' ? (
        <>
          <h2 className="step-title">Welches Modell war das?</h2>
          <OptionList options={options} onPick={pickModel} />
        </>
      ) : (
        <p className="step-hint muted">
          {phase === 'showing' ? 'Gut hinschauen …' : 'Die Antworten erscheinen, sobald das Foto wieder weg ist.'}
        </p>
      )}
    </>
  )
}
