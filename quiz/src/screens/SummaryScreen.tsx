import { useEffect, useMemo, useRef } from 'react'
import { Swatch } from '../components/ColourPicker'
import { Picture } from '../components/Picture'
import { classLabel, classMap } from '../lib/catalogue'
import { ZOOM_MAX_POINTS, formatPercent } from '../lib/round'
import { accuracy, classRows, roundTallies } from '../lib/stats'
import type { AnswerResult, Catalogue, CatalogueImage, Mode } from '../types'
import { MODE_TITLES } from './quiz/common'

interface SummaryScreenProps {
  catalogue: Catalogue
  mode: Mode
  results: AnswerResult[]
  onAgain: () => void
  onHome: () => void
}

const THUMB_SPEC = { sizes: '96px', maxWidth: 640 }

export function SummaryScreen({ catalogue, mode, results, onAgain, onHome }: SummaryScreenProps) {
  const classes = useMemo(() => classMap(catalogue), [catalogue])
  const images = useMemo(() => new Map(catalogue.images.map((i) => [i.id, i])), [catalogue])
  const tallies = roundTallies(results)
  const rows = classRows(tallies.perClass, catalogue.classes)
  const correct = tallies.total.correct
  const n = results.length
  const points = results.reduce((s, r) => s + (r.points ?? 0), 0)
  const mistakes = results.filter((r) => !r.correct || (r.colourAsked && !r.colourCorrect))
  const again = useRef<HTMLButtonElement>(null)
  useEffect(() => again.current?.focus({ preventScroll: true }), [])

  const label = (id: string) => {
    const c = classes.get(id)
    return c ? classLabel(c) : id
  }

  return (
    <div className="screen summary">
      <header className="page-header">
        <h1>Runde beendet</h1>
        <p className="subtitle">{MODE_TITLES[mode]}</p>
      </header>
      <main>
        {n === 0 ? (
          <section className="card">
            <p>Du hast in dieser Runde keine Frage beantwortet.</p>
          </section>
        ) : (
          <>
            <section className="card score-card" data-testid="round-score">
              {mode === 'zoom' ? (
                <>
                  <p className="score-big">
                    {points} <span className="score-of">von {n * ZOOM_MAX_POINTS} Punkten</span>
                  </p>
                  <p>
                    {correct} von {n} erkannt · {formatPercent(accuracy(tallies.total))}
                  </p>
                </>
              ) : (
                <>
                  <p className="score-big">
                    {correct} <span className="score-of">von {n} richtig</span>
                  </p>
                  <p>Trefferquote: {formatPercent(accuracy(tallies.total))}</p>
                </>
              )}
              {tallies.colour.asked > 0 && (
                <p>
                  Farbe: {tallies.colour.correct} von {tallies.colour.asked} richtig · {formatPercent(accuracy(tallies.colour))}
                </p>
              )}
            </section>

            <section className="card">
              <h2 className="section-title">Nach Modell</h2>
              <ul className="bars">
                {rows.map((r) => (
                  <li key={r.classId}>
                    <span className="bar-label">{r.label}</span>
                    <span className="bar-value">
                      {r.correct}/{r.asked} · {formatPercent(r.accuracy)}
                    </span>
                    <span className="bar" aria-hidden="true">
                      <span style={{ width: `${(r.accuracy ?? 0) * 100}%` }} />
                    </span>
                  </li>
                ))}
              </ul>
            </section>

            <section className="card">
              <h2 className="section-title">{mistakes.length === 0 ? 'Keine Fehler – super!' : `Fehler (${mistakes.length})`}</h2>
              {mistakes.length > 0 && (
                <ul className="mistakes">
                  {mistakes.map((r, i) => {
                    const img = images.get(r.imageId) as CatalogueImage | undefined
                    const wrongPicks = r.picked.filter((p) => p !== r.classId)
                    return (
                      <li key={`${r.imageId}-${i}`} className="mistake">
                        {img && <Picture image={img} spec={THUMB_SPEC} alt="" className="mistake-thumb" loading="lazy" />}
                        <div className="mistake-text">
                          <p>
                            Richtig: <strong>{label(r.classId)}</strong>
                          </p>
                          {!r.correct && wrongPicks.length > 0 && (
                            <p className="muted small">
                              {wrongPicks.length === 1 ? 'Deine Antwort' : 'Deine Tipps'}: {wrongPicks.map(label).join(', ')}
                            </p>
                          )}
                          {r.correct && <p className="muted small">Modell richtig</p>}
                          {r.colourAsked && !r.colourCorrect && img && (
                            <p className="muted small mistake-colour">
                              <Swatch code={img.colour} small /> Farbe: {catalogue.colours[img.colour] ?? img.colour}
                              {r.colourPicked && ` (deine Antwort: ${catalogue.colours[r.colourPicked] ?? r.colourPicked})`}
                            </p>
                          )}
                        </div>
                      </li>
                    )
                  })}
                </ul>
              )}
            </section>
          </>
        )}
        <div className="actions">
          <button ref={again} type="button" className="button button-primary" onClick={onAgain}>
            Nochmal
          </button>
          <button type="button" className="button" onClick={onHome}>
            Zur Auswahl
          </button>
        </div>
      </main>
    </div>
  )
}
