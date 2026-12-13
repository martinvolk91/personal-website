import { useState } from 'react'
import { Feedback } from '../../components/Feedback'
import { OptionList } from '../../components/OptionList'
import { ImageFailed, PhotoFrame, Spinner } from '../../components/PhotoFrame'
import { type ImageStatus, Picture } from '../../components/Picture'
import { useKeyboard } from '../../hooks'
import type { CarClass } from '../../types'
import { type QuestionProps, RESPONSIVE_SPEC, optionClasses } from './common'

/** "Ganzes Bild": the whole photo, untimed, multiple choice. */
export function FullQuestion({ question, catalogue, classes, isLast, onAnswered, onNext, onSkip }: QuestionProps) {
  const { image } = question
  const [status, setStatus] = useState<ImageStatus>('loading')
  const [picked, setPicked] = useState<string | null>(null)
  const options = optionClasses(question, classes)
  const correctClass = classes.get(image.class_id) as CarClass
  const answered = picked !== null

  const pick = (id: string) => {
    if (answered || status !== 'ready') return
    setPicked(id)
    onAnswered({ imageId: image.id, classId: image.class_id, picked: [id], correct: id === image.class_id })
  }

  useKeyboard({
    onDigit: (i) => {
      const o = options[i]
      if (o) pick(o.id)
    },
    onPrimary: () => answered && onNext(),
  })

  return (
    <>
      <PhotoFrame
        image={image}
        phase={status}
        overlay={status === 'loading' ? <Spinner /> : status === 'error' ? <ImageFailed onSkip={onSkip} /> : null}
      >
        <Picture image={image} spec={RESPONSIVE_SPEC} alt="Welches Auto ist das?" imgClassName="photo" onStatus={setStatus} draggable={false} />
      </PhotoFrame>
      {answered ? (
        <Feedback
          image={image}
          correctClass={correctClass}
          correct={picked === image.class_id}
          wrongPicks={picked !== image.class_id ? options.filter((o) => o.id === picked) : []}
          colours={catalogue.colours}
          isLast={isLast}
          onNext={onNext}
        />
      ) : (
        <>
          <h2 className="step-title">Welches Modell ist das?</h2>
          <OptionList options={options} onPick={pick} allDisabled={status !== 'ready'} />
        </>
      )}
    </>
  )
}
