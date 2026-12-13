import { type CSSProperties, type ReactNode, useEffect } from 'react'
import { checkSession } from '../api'
import type { CatalogueImage } from '../types'

interface PhotoFrameProps {
  image: CatalogueImage
  children: ReactNode
  /** Overlay content (mask, spinner, buttons) drawn above the photo. */
  overlay?: ReactNode
  phase?: string
  className?: string
}

/** A box with the photo's aspect ratio, as large as fits the column and about half the screen height. */
export function PhotoFrame({ image, children, overlay, phase, className = '' }: PhotoFrameProps) {
  const style = {
    '--ratio': `${image.width} / ${image.height}`,
    '--ratio-num': image.width / image.height,
  } as CSSProperties
  return (
    <div className={`frame ${className}`} style={style} data-image-id={image.id} data-phase={phase}>
      {children}
      {overlay && <div className="frame-overlay">{overlay}</div>}
    </div>
  )
}

export function Spinner({ label = 'Foto lädt …' }: { label?: string }) {
  return (
    <div className="spinner-wrap" role="status">
      <span className="spinner" aria-hidden="true" />
      <span className="spinner-label">{label}</span>
    </div>
  )
}

export function ImageFailed({ onSkip }: { onSkip: () => void }) {
  // A failed image may mean the login session expired (401): then go to the login page.
  useEffect(() => {
    checkSession().catch(() => {
      /* redirecting to the login page */
    })
  }, [])
  return (
    <div className="frame-message" role="alert">
      <p>Das Foto konnte nicht geladen werden.</p>
      <button type="button" className="button" onClick={onSkip}>
        Frage überspringen
      </button>
    </div>
  )
}
