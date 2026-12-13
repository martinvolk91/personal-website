import { type JSX, useState } from 'react'
import { IconGrid, IconPhoto, IconTimer, IconZoom } from '../components/Icons'
import { CREDITS_URL, LOGOUT_URL } from '../config'
import { FLASH_MAX, FLASH_MIN, FLASH_STEP, type Settings, normaliseFlashSeconds } from '../lib/settings'
import { formatPercent, formatSeconds } from '../lib/round'
import { type Stats, accuracy, classRows } from '../lib/stats'
import type { Catalogue, Mode, RoundSize } from '../types'

interface StartScreenProps {
  catalogue: Catalogue
  settings: Settings
  stats: Stats
  onSettings: (s: Settings) => void
  onStart: (mode: Mode) => void
  onGallery: () => void
  onResetStats: () => void
}

const MODES: { mode: Mode; title: string; text: string; icon: () => JSX.Element }[] = [
  { mode: 'full', title: 'Ganzes Bild', text: 'Das ganze Foto, ohne Zeitlimit. Zum Einstieg.', icon: IconPhoto },
  { mode: 'flash', title: 'Kurz gezeigt', text: 'Das Foto ist nur kurz zu sehen – wie im Vorbeifahren.', icon: IconTimer },
  { mode: 'zoom', title: 'Detail-Zoom', text: 'Erst nur ein Ausschnitt. Je früher du richtig liegst, desto mehr Punkte.', icon: IconZoom },
]

const ROUND_SIZES: { value: RoundSize; label: string }[] = [
  { value: 10, label: '10' },
  { value: 20, label: '20' },
  { value: 'all', label: 'Alle' },
]

const FLASH_PRESETS = [1, 2, 3]

export function StartScreen({ catalogue, settings, stats, onSettings, onStart, onGallery, onResetStats }: StartScreenProps) {
  const set = (patch: Partial<Settings>) => onSettings({ ...settings, ...patch })
  // Text being typed into the custom duration field (null: show the setting).
  const [flashDraft, setFlashDraft] = useState<string | null>(null)
  const [confirmReset, setConfirmReset] = useState(false)

  const commitFlash = (text: string) => {
    const v = normaliseFlashSeconds(text)
    if (v !== null) set({ flashSeconds: v })
    setFlashDraft(null)
  }

  const rows = classRows(stats.perClass, catalogue.classes)
  const total = stats.total
  const imageCount = catalogue.images.length
  const modeTitle = MODES.find((m) => m.mode === settings.mode)?.title ?? 'Ganzes Bild'
  // What Start will do, e.g. "Kurz gezeigt · 10 Fragen · 2 s · mit Farbe"
  const startSummary = [
    modeTitle,
    settings.roundSize === 'all' ? `alle ${imageCount} Fotos` : `${settings.roundSize} Fragen`,
    ...(settings.mode === 'flash' ? [formatSeconds(settings.flashSeconds), ...(settings.askColour ? ['mit Farbe'] : [])] : []),
  ].join(' · ')

  return (
    <div className="screen start">
      <header className="start-header">
        <h1>Autoquiz</h1>
        <p className="subtitle">Fahrzeuge erkennen üben</p>
      </header>

      <main>
        <section aria-labelledby="modes-title">
          <h2 id="modes-title" className="section-title">
            Was möchtest du üben?
          </h2>
          <div className="modes" role="radiogroup" aria-labelledby="modes-title">
            {MODES.map((m) => {
              const selected = m.mode === settings.mode
              return (
                <button
                  key={m.mode}
                  type="button"
                  role="radio"
                  aria-checked={selected}
                  className={`mode-card mode-${m.mode}${selected ? ' selected' : ''}`}
                  onClick={() => set({ mode: m.mode })}
                >
                  <span className="mode-icon" aria-hidden="true">
                    <m.icon />
                  </span>
                  <span className="mode-text">
                    <span className="mode-title">{m.title}</span>
                    <span className="mode-desc">{m.text}</span>
                  </span>
                  <span className="mode-check" aria-hidden="true" />
                </button>
              )
            })}
          </div>
        </section>

        <section className="card settings" aria-labelledby="settings-title">
          <h2 id="settings-title" className="section-title">
            Einstellungen: {modeTitle}
          </h2>
          <div className="setting">
            <p className="setting-label" id="round-size-label">
              Fragen pro Runde
            </p>
            <div className="segmented" role="radiogroup" aria-labelledby="round-size-label">
              {ROUND_SIZES.map((r) => (
                <button
                  key={String(r.value)}
                  type="button"
                  role="radio"
                  aria-checked={settings.roundSize === r.value}
                  className={settings.roundSize === r.value ? 'active' : ''}
                  onClick={() => set({ roundSize: r.value })}
                >
                  {r.value === 'all' ? `${r.label} (${imageCount})` : r.label}
                </button>
              ))}
            </div>
          </div>

          {settings.mode === 'flash' && (
            <>
              <div className="setting" role="group" aria-labelledby="flash-label">
                <p className="setting-label" id="flash-label">
                  Anzeigedauer
                </p>
                <div className="flash-row">
                  <div className="segmented" role="radiogroup" aria-labelledby="flash-label">
                    {FLASH_PRESETS.map((sec) => (
                      <button
                        key={sec}
                        type="button"
                        role="radio"
                        aria-checked={settings.flashSeconds === sec}
                        className={settings.flashSeconds === sec ? 'active' : ''}
                        onClick={() => set({ flashSeconds: sec })}
                      >
                        {formatSeconds(sec)}
                      </button>
                    ))}
                  </div>
                  <label className="flash-custom">
                    <span>Eigene:</span>
                    <input
                      type="number"
                      inputMode="decimal"
                      min={FLASH_MIN}
                      max={FLASH_MAX}
                      step={FLASH_STEP}
                      value={flashDraft ?? String(settings.flashSeconds)}
                      aria-label="Eigene Anzeigedauer in Sekunden (0,5 bis 10)"
                      className={FLASH_PRESETS.includes(settings.flashSeconds) ? '' : 'active'}
                      onChange={(e) => {
                        setFlashDraft(e.target.value)
                        const v = normaliseFlashSeconds(e.target.value)
                        // Apply valid in-range values at once; clamp/round on blur.
                        if (v !== null && Number(e.target.value) === v) set({ flashSeconds: v })
                      }}
                      onBlur={(e) => commitFlash(e.target.value)}
                      onKeyDown={(e) => {
                        if (e.key === 'Enter') commitFlash((e.target as HTMLInputElement).value)
                      }}
                    />
                    <span>s</span>
                  </label>
                </div>
                <p className="muted small">0,5 bis 10 Sekunden, in Schritten von 0,5.</p>
              </div>

              <label className="setting checkbox">
                <input type="checkbox" checked={settings.askColour} onChange={(e) => set({ askColour: e.target.checked })} />
                <span>Farbe auch abfragen</span>
              </label>
            </>
          )}
        </section>

        <div className="start-bar">
          <button type="button" className="button button-primary button-big start-button" onClick={() => onStart(settings.mode)}>
            <span className="start-main">Starten</span>
            <span className="start-sub">{startSummary}</span>
          </button>
        </div>

        <section aria-labelledby="learn-title">
          <h2 id="learn-title" className="section-title">
            Lernen
          </h2>
          <div className="modes">
            <button type="button" className="mode-card mode-gallery" onClick={onGallery}>
              <span className="mode-icon" aria-hidden="true">
                <IconGrid />
              </span>
              <span className="mode-text">
                <span className="mode-title">Modelle ansehen</span>
                <span className="mode-desc">Alle Modelle mit Fotos, nach Ansicht sortiert.</span>
              </span>
            </button>
          </div>
          <p className="muted small catalogue-info">
            {catalogue.classes.length} Modelle, {imageCount} Fotos
          </p>
        </section>

        <section className="card stats" aria-labelledby="stats-title">
          <h2 id="stats-title" className="section-title">
            Deine Statistik
          </h2>
          {total.asked === 0 ? (
            <p className="muted">Noch keine Fragen beantwortet.</p>
          ) : (
            <>
              <p className="stats-total" data-testid="lifetime-total">
                Bisher {total.asked} {total.asked === 1 ? 'Frage' : 'Fragen'}, {formatPercent(accuracy(total))} richtig
              </p>
              {stats.colour.asked > 0 && (
                <p className="muted small">
                  Farbe: {stats.colour.asked} {stats.colour.asked === 1 ? 'Frage' : 'Fragen'}, {formatPercent(accuracy(stats.colour))} richtig
                </p>
              )}
              {rows.length > 0 && (
                <details className="stats-details">
                  <summary>Nach Modell</summary>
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
                </details>
              )}
              {confirmReset ? (
                <div className="confirm" role="group" aria-label="Statistik zurücksetzen?">
                  <span>Wirklich alles zurücksetzen?</span>
                  <button
                    type="button"
                    className="button button-danger button-small"
                    onClick={() => {
                      onResetStats()
                      setConfirmReset(false)
                    }}
                  >
                    Ja, zurücksetzen
                  </button>
                  <button type="button" className="button button-small" onClick={() => setConfirmReset(false)}>
                    Abbrechen
                  </button>
                </div>
              ) : (
                <button type="button" className="button button-quiet button-small" onClick={() => setConfirmReset(true)}>
                  Statistik zurücksetzen
                </button>
              )}
            </>
          )}
        </section>
      </main>

      <footer className="footer">
        <a href={CREDITS_URL} target="_blank" rel="noopener">
          Bildnachweise
        </a>
        <a href={LOGOUT_URL}>Abmelden</a>
      </footer>
    </div>
  )
}
