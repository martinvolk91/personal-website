import { type JSX, useMemo, useState } from 'react'
import { Preload } from '../components/Picture'
import { useScrollTop } from '../hooks'
import { classMap } from '../lib/catalogue'
import type { Settings } from '../lib/settings'
import type { AnswerResult, Catalogue, Mode, Question } from '../types'
import { MODE_TITLES, type QuestionProps, specForMode } from './quiz/common'
import { FlashQuestion } from './quiz/FlashQuestion'
import { FullQuestion } from './quiz/FullQuestion'
import { ZoomQuestion } from './quiz/ZoomQuestion'

interface QuizScreenProps {
  catalogue: Catalogue
  mode: Mode
  settings: Settings
  questions: Question[]
  /** Round over (all answered, or ended early): the answers so far. */
  onFinish: (results: AnswerResult[]) => void
}

const QUESTION_VIEWS: Record<Mode, (p: QuestionProps) => JSX.Element> = {
  full: FullQuestion,
  flash: FlashQuestion,
  zoom: ZoomQuestion,
}

export function QuizScreen({ catalogue, mode, settings, questions, onFinish }: QuizScreenProps) {
  const [index, setIndex] = useState(0)
  const [results, setResults] = useState<AnswerResult[]>([])
  const classes = useMemo(() => classMap(catalogue), [catalogue])
  useScrollTop(index)

  const question = questions[index]
  const next = questions[index + 1]

  const advance = () => {
    if (index + 1 >= questions.length) onFinish(results)
    else setIndex(index + 1)
  }

  if (!question) return null
  const View = QUESTION_VIEWS[mode]
  const correct = results.filter((r) => r.correct).length
  const points = results.reduce((s, r) => s + (r.points ?? 0), 0)

  return (
    <div className="screen quiz" data-mode={mode}>
      <header className="quiz-header">
        <div className="quiz-header-row">
          <span className="quiz-title">
            <span className="quiz-mode">{MODE_TITLES[mode]}</span>
            <span className="quiz-progress-text">
              Frage {index + 1} von {questions.length}
            </span>
          </span>
          <span className="quiz-score" data-testid="score">
            {mode === 'zoom' ? `${points} ${points === 1 ? 'Punkt' : 'Punkte'}` : `${correct} richtig`}
          </span>
          <button type="button" className="button button-quiet button-small" onClick={() => onFinish(results)}>
            Beenden
          </button>
        </div>
        <div
          className="progress"
          role="progressbar"
          aria-label="Fortschritt"
          aria-valuemin={0}
          aria-valuemax={questions.length}
          aria-valuenow={index}
        >
          <span style={{ width: `${(index / questions.length) * 100}%` }} />
        </div>
      </header>
      <main className="quiz-body">
        <View
          key={question.image.id}
          question={question}
          catalogue={catalogue}
          classes={classes}
          settings={settings}
          isFirst={index === 0}
          isLast={index + 1 >= questions.length}
          onAnswered={(r) => setResults((rs) => [...rs, r])}
          onNext={advance}
          onSkip={advance}
        />
        <Preload image={next?.image} spec={specForMode(mode)} />
      </main>
    </div>
  )
}
