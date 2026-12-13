import { colourSwatch } from '../lib/catalogue'

export function Swatch({ code, small = false }: { code: string; small?: boolean }) {
  return <span className={`swatch${small ? ' swatch-small' : ''} swatch-${code}`} style={{ background: colourSwatch(code) }} aria-hidden="true" />
}

interface ColourPickerProps {
  colours: Record<string, string>
  onPick: (code: string) => void
}

/** The colour codes from the catalogue as buttons with German names and swatches. */
export function ColourPicker({ colours, onPick }: ColourPickerProps) {
  const entries = Object.entries(colours)
  return (
    <div className="colour-step">
      <h2 className="step-title">Welche Farbe hatte das Auto?</h2>
      <ol className="colours" aria-label="Farben">
        {entries.map(([code, name], i) => (
          <li key={code}>
            <button type="button" className="colour" onClick={() => onPick(code)} data-colour={code}>
              <Swatch code={code} />
              <span className="colour-name">{name}</span>
              {i < 9 && (
                <span className="option-key colour-key" aria-hidden="true">
                  {i + 1}
                </span>
              )}
            </button>
          </li>
        ))}
      </ol>
    </div>
  )
}
