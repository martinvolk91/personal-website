import { type CSSProperties, type Ref, useEffect, useImperativeHandle, useLayoutEffect, useRef } from 'react'
import { CATALOGUE_URL } from '../config'
import { renditions } from '../lib/catalogue'
import type { CatalogueImage } from '../types'

/** Formats in order of preference; the browser takes the first it supports. */
const FORMATS = [
  { key: 'avif', type: 'image/avif' },
  { key: 'webp', type: 'image/webp' },
] as const

export type ImageStatus = 'loading' | 'ready' | 'error'

export interface PictureSpec {
  /** sizes attribute for the responsive srcset. */
  sizes: string
  /** Only offer the widest rendition (zoom mode), or only renditions up to maxWidth. */
  widestOnly?: boolean
  maxWidth?: number
}

interface Source {
  type: string
  srcSet: string
}

export function pictureSources(image: CatalogueImage, spec: PictureSpec): { sources: Source[]; fallback: string } {
  const sources: Source[] = []
  let fallback = ''
  for (const f of FORMATS) {
    let list = renditions(image, f.key, CATALOGUE_URL)
    if (spec.maxWidth) {
      const capped = list.filter((r) => r.width <= (spec.maxWidth as number))
      list = capped.length ? capped : list.slice(-1)
    }
    if (spec.widestOnly) list = list.slice(0, 1)
    if (list.length === 0) continue
    sources.push({ type: f.type, srcSet: list.map((r) => `${r.url} ${r.width}w`).join(', ') })
    // <img src>: a middle-sized WebP (or whatever exists) for browsers without <source> support.
    if (f.key === 'webp' || !fallback) fallback = (list.find((r) => r.width <= 640) ?? list[list.length - 1])?.url ?? fallback
  }
  return { sources, fallback }
}

interface PictureProps {
  image: CatalogueImage
  spec: PictureSpec
  alt: string
  className?: string
  imgClassName?: string
  style?: CSSProperties
  imgStyle?: CSSProperties
  loading?: 'eager' | 'lazy'
  /** Called once the image has loaded and decoded (img.decode()). */
  onStatus?: (status: ImageStatus) => void
  imgRef?: Ref<HTMLImageElement | null>
  draggable?: boolean
}

/**
 * <picture> with AVIF and WebP sources built from files.<format>.<width>.
 * Reports 'ready' only after img.decode() resolved, so timers can start then.
 */
export function Picture({ image, spec, alt, className, imgClassName, style, imgStyle, loading = 'eager', onStatus, imgRef, draggable }: PictureProps) {
  const { sources, fallback } = pictureSources(image, spec)
  const ref = useRef<HTMLImageElement>(null)
  useImperativeHandle(imgRef, () => ref.current as HTMLImageElement, [])
  const statusCb = useRef(onStatus)
  useLayoutEffect(() => {
    statusCb.current = onStatus
  })

  useEffect(() => {
    const img = ref.current
    if (!img) return
    let cancelled = false
    statusCb.current?.('loading')
    img
      .decode()
      .then(() => {
        if (!cancelled) statusCb.current?.('ready')
      })
      .catch(() => {
        if (cancelled) return
        // decode() can reject although the image is usable (e.g. source switch); trust complete + size.
        if (img.complete) statusCb.current?.(img.naturalWidth > 0 ? 'ready' : 'error')
        else
          img.addEventListener(
            'load',
            () => {
              if (!cancelled) statusCb.current?.('ready')
            },
            { once: true },
          )
      })
    const onError = () => {
      if (!cancelled) statusCb.current?.('error')
    }
    img.addEventListener('error', onError)
    return () => {
      cancelled = true
      img.removeEventListener('error', onError)
    }
    // Runs again when the image changes (the <img> element is reused).
    // oxlint-disable-next-line react/exhaustive-effect-dependencies
  }, [image.id])

  return (
    <picture className={className} style={style}>
      {sources.map((s) => (
        <source key={s.type} type={s.type} srcSet={s.srcSet} sizes={spec.widestOnly ? undefined : spec.sizes} />
      ))}
      <img
        ref={ref}
        src={fallback}
        alt={alt}
        width={image.width}
        height={image.height}
        loading={loading}
        decoding="async"
        className={imgClassName}
        style={imgStyle}
        draggable={draggable}
      />
    </picture>
  )
}

/** Loads (and decodes) the next question's image in the background, with the same sources. */
export function Preload({ image, spec }: { image: CatalogueImage | undefined; spec: PictureSpec }) {
  if (!image) return null
  return (
    <div className="preload" aria-hidden="true">
      <Picture key={image.id} image={image} spec={spec} alt="" />
    </div>
  )
}
