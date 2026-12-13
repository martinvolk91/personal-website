import type { Mode, RoundSize } from '../types'

export interface Settings {
  /** Mode selected on the start screen (started with the Start button). */
  mode: Mode
  roundSize: RoundSize
  /** "Kurz gezeigt": how long the photo is visible, in seconds (0.5–10, step 0.5). */
  flashSeconds: number
  /** "Kurz gezeigt": also ask for the colour. */
  askColour: boolean
}

export const SETTINGS_KEY = 'autoquiz.settings.v1'
export const FLASH_MIN = 0.5
export const FLASH_MAX = 10
export const FLASH_STEP = 0.5

export const DEFAULT_SETTINGS: Settings = { mode: 'full', roundSize: 10, flashSeconds: 2, askColour: false }
const MODES: readonly Mode[] = ['full', 'flash', 'zoom']

/** Clamps to 0.5–10 s and rounds to 0.5 s steps; null if not a number. */
export function normaliseFlashSeconds(v: unknown): number | null {
  const n = typeof v === 'string' ? (v.trim() === '' ? NaN : Number(v.trim().replace(',', '.'))) : typeof v === 'number' ? v : NaN
  if (!Number.isFinite(n)) return null
  const stepped = Math.round(n / FLASH_STEP) * FLASH_STEP
  return Math.min(FLASH_MAX, Math.max(FLASH_MIN, stepped))
}

export function parseSettings(json: string | null): Settings {
  if (!json) return { ...DEFAULT_SETTINGS }
  try {
    const v = JSON.parse(json) as Partial<Settings>
    const roundSize: RoundSize = v.roundSize === 20 || v.roundSize === 'all' || v.roundSize === 10 ? v.roundSize : DEFAULT_SETTINGS.roundSize
    return {
      mode: MODES.includes(v.mode as Mode) ? (v.mode as Mode) : DEFAULT_SETTINGS.mode,
      roundSize,
      flashSeconds: normaliseFlashSeconds(v.flashSeconds) ?? DEFAULT_SETTINGS.flashSeconds,
      askColour: typeof v.askColour === 'boolean' ? v.askColour : DEFAULT_SETTINGS.askColour,
    }
  } catch {
    return { ...DEFAULT_SETTINGS }
  }
}

/** localStorage that never throws (private mode, quota, disabled storage). */
export const storage = {
  get(key: string): string | null {
    try {
      return window.localStorage.getItem(key)
    } catch {
      return null
    }
  },
  set(key: string, value: string): void {
    try {
      window.localStorage.setItem(key, value)
    } catch {
      /* ignore */
    }
  },
  remove(key: string): void {
    try {
      window.localStorage.removeItem(key)
    } catch {
      /* ignore */
    }
  },
}
