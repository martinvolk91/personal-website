import { useEffect, useLayoutEffect, useRef } from 'react'

export interface KeyHandlers {
  /** Digit keys 1–9: index 0–8. */
  onDigit?: (index: number) => void
  /** Enter or Space (when no button or field has focus; a focused button handles them itself). */
  onPrimary?: () => void
  onEscape?: () => void
  onArrow?: (dir: -1 | 1) => void
}

function isEditable(t: EventTarget | null): boolean {
  if (!(t instanceof HTMLElement)) return false
  return t.isContentEditable || t instanceof HTMLInputElement || t instanceof HTMLTextAreaElement || t instanceof HTMLSelectElement
}

/** Desktop keyboard shortcuts. The latest handlers are used without re-subscribing. */
export function useKeyboard(handlers: KeyHandlers, enabled = true): void {
  const ref = useRef(handlers)
  useLayoutEffect(() => {
    ref.current = handlers
  })
  useEffect(() => {
    if (!enabled) return
    const onKey = (e: KeyboardEvent) => {
      if (e.defaultPrevented || e.ctrlKey || e.metaKey || e.altKey || e.repeat) return
      const h = ref.current
      if (e.key === 'Escape' && h.onEscape) {
        h.onEscape()
        return
      }
      if (isEditable(e.target)) return
      if (/^[1-9]$/.test(e.key) && h.onDigit) {
        e.preventDefault()
        h.onDigit(Number(e.key) - 1)
      } else if ((e.key === 'Enter' || e.key === ' ') && h.onPrimary) {
        // A focused button gets its own click from Enter/Space.
        if (e.target instanceof HTMLButtonElement || e.target instanceof HTMLAnchorElement) return
        e.preventDefault()
        h.onPrimary()
      } else if ((e.key === 'ArrowLeft' || e.key === 'ArrowRight') && h.onArrow) {
        e.preventDefault()
        h.onArrow(e.key === 'ArrowLeft' ? -1 : 1)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [enabled])
}

/** Scrolls to the top when `key` changes (new screen or question). */
export function useScrollTop(key: unknown): void {
  useEffect(() => {
    window.scrollTo({ top: 0, behavior: 'instant' as ScrollBehavior })
    // oxlint-disable-next-line react/exhaustive-effect-dependencies -- runs again on purpose when key changes
  }, [key])
}
