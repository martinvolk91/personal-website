import { classLabel } from '../lib/catalogue'
import type { CarClass } from '../types'

export type OptionState = 'idle' | 'wrong' | 'right' | 'picked'

interface OptionListProps {
  options: CarClass[]
  states?: Record<string, OptionState>
  /** Option ids that can't be picked (wrong in zoom mode, or everything after answering). */
  disabled?: (id: string) => boolean
  onPick: (id: string) => void
  allDisabled?: boolean
}

/** Multiple-choice answers: large tap targets; keys 1–9 are handled by the parent. */
export function OptionList({ options, states = {}, disabled, onPick, allDisabled }: OptionListProps) {
  return (
    <ol className="options" aria-label="Antworten">
      {options.map((c, i) => {
        const state = states[c.id] ?? 'idle'
        const isDisabled = allDisabled || (disabled ? disabled(c.id) : false)
        return (
          <li key={c.id}>
            <button
              type="button"
              className={`option option-${state}`}
              disabled={isDisabled}
              aria-pressed={state === 'picked' ? true : undefined}
              onClick={() => onPick(c.id)}
              data-class-id={c.id}
            >
              <span className="option-key" aria-hidden="true">
                {i + 1}
              </span>
              <span className="option-text">
                <span className="option-label">{classLabel(c)}</span>
                {c.years && <span className="option-years">{c.years}</span>}
              </span>
              {state === 'wrong' && (
                <span className="option-mark" aria-label="falsch">
                  ✕
                </span>
              )}
              {state === 'right' && (
                <span className="option-mark" aria-label="richtig">
                  ✓
                </span>
              )}
            </button>
          </li>
        )
      })}
    </ol>
  )
}
