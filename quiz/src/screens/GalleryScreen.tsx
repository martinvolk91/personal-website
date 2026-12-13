import { useEffect, useMemo, useRef, useState } from 'react'
import { Swatch } from '../components/ColourPicker'
import { Credit } from '../components/Credit'
import { Picture, type PictureSpec } from '../components/Picture'
import { useKeyboard } from '../hooks'
import { classLabel, viewName } from '../lib/catalogue'
import type { CarClass, Catalogue, CatalogueImage } from '../types'

const THUMB_SPEC: PictureSpec = { sizes: '(min-width: 800px) 170px, calc((100vw - 48px) / 2)', maxWidth: 640 }
const LARGE_SPEC: PictureSpec = { sizes: '(min-width: 1000px) 960px, 100vw' }

interface GalleryScreenProps {
  catalogue: Catalogue
  onBack: () => void
}

interface ClassGroup {
  cls: CarClass
  /** Images in display order (grouped by view). */
  images: CatalogueImage[]
  byView: { view: string; images: CatalogueImage[] }[]
}

/** "Modelle ansehen": every class with its photos grouped by view; tap for a larger view with credit. */
export function GalleryScreen({ catalogue, onBack }: GalleryScreenProps) {
  const groups = useMemo<ClassGroup[]>(() => {
    const views = [...catalogue.views, ...new Set(catalogue.images.map((i) => i.view).filter((v) => !catalogue.views.includes(v)))]
    return catalogue.classes.map((cls) => {
      const mine = catalogue.images.filter((i) => i.class_id === cls.id)
      const byView = views.map((view) => ({ view, images: mine.filter((i) => i.view === view) })).filter((g) => g.images.length > 0)
      return { cls, byView, images: byView.flatMap((g) => g.images) }
    })
  }, [catalogue])

  const [open, setOpen] = useState<{ group: number; index: number } | null>(null)

  return (
    <div className="screen gallery">
      <header className="page-header gallery-header">
        <button type="button" className="button button-quiet button-small back" onClick={onBack}>
          ← Zur Auswahl
        </button>
        <h1>Modelle ansehen</h1>
        <nav className="chips" aria-label="Zu Modell springen">
          {groups.map((g) => (
            <button
              key={g.cls.id}
              type="button"
              className="chip"
              onClick={() => document.getElementById(`class-${g.cls.id}`)?.scrollIntoView({ behavior: 'smooth', block: 'start' })}
            >
              {classLabel(g.cls)}
            </button>
          ))}
        </nav>
      </header>
      <main>
        {groups.map((g, gi) => (
          <section key={g.cls.id} id={`class-${g.cls.id}`} className="class-section" aria-labelledby={`class-title-${g.cls.id}`}>
            <div className="class-head">
              <h2 id={`class-title-${g.cls.id}`}>{classLabel(g.cls)}</h2>
              {g.cls.years && <p className="class-years">{g.cls.years}</p>}
              {g.cls.aliases && g.cls.aliases.length > 0 && <p className="muted small">Auch: {g.cls.aliases.join(', ')}</p>}
            </div>
            {g.byView.map((v) => (
              <div key={v.view} className="view-group">
                <h3 className="view-title">
                  {viewName(v.view)} <span className="muted">({v.images.length})</span>
                </h3>
                <ul className="thumbs">
                  {v.images.map((img) => (
                    <li key={img.id}>
                      <button
                        type="button"
                        className="thumb"
                        aria-label={`${classLabel(g.cls)}, ${viewName(img.view)} – größer anzeigen`}
                        onClick={() => setOpen({ group: gi, index: g.images.indexOf(img) })}
                      >
                        <Picture image={img} spec={THUMB_SPEC} alt="" loading="lazy" />
                      </button>
                    </li>
                  ))}
                </ul>
              </div>
            ))}
          </section>
        ))}
      </main>
      {open && groups[open.group] && (
        <Lightbox
          group={groups[open.group] as ClassGroup}
          index={open.index}
          colours={catalogue.colours}
          onIndex={(index) => setOpen({ group: open.group, index })}
          onClose={() => setOpen(null)}
        />
      )}
    </div>
  )
}

interface LightboxProps {
  group: ClassGroup
  index: number
  colours: Record<string, string>
  onIndex: (i: number) => void
  onClose: () => void
}

function Lightbox({ group, index, colours, onIndex, onClose }: LightboxProps) {
  const ref = useRef<HTMLDialogElement>(null)
  const img = group.images[index]
  const count = group.images.length
  const go = (d: number) => onIndex((index + d + count) % count)

  useEffect(() => {
    const dlg = ref.current
    if (dlg && !dlg.open) dlg.showModal()
    return () => dlg?.close()
  }, [])

  useKeyboard({ onArrow: (d) => count > 1 && go(d) })

  if (!img) return null
  return (
    <dialog
      ref={ref}
      className="lightbox"
      aria-label={`${classLabel(group.cls)} – Foto ${index + 1} von ${count}`}
      onCancel={(e) => {
        e.preventDefault()
        onClose()
      }}
      onClick={(e) => {
        // A click on the backdrop (outside the content) closes the dialog.
        if (e.target === e.currentTarget) onClose()
      }}
    >
      <div className="lightbox-content">
        <div className="lightbox-image" style={{ aspectRatio: `${img.width} / ${img.height}` }}>
          <Picture key={img.id} image={img} spec={LARGE_SPEC} alt={`${classLabel(group.cls)}, ${viewName(img.view)}`} />
        </div>
        <div className="lightbox-info">
          <p className="lightbox-title">
            <strong>{classLabel(group.cls)}</strong>
            {group.cls.years && <span className="muted"> · {group.cls.years}</span>}
          </p>
          <p className="muted small lightbox-meta">
            {viewName(img.view)} · <Swatch code={img.colour} small /> {colours[img.colour] ?? img.colour} · Foto {index + 1} von {count}
          </p>
          <Credit credit={img.credit} />
        </div>
        <div className="lightbox-actions">
          <button type="button" className="button" onClick={() => go(-1)} disabled={count < 2} aria-label="Vorheriges Foto">
            ←
          </button>
          <button type="button" className="button button-primary" onClick={onClose} autoFocus>
            Schließen
          </button>
          <button type="button" className="button" onClick={() => go(1)} disabled={count < 2} aria-label="Nächstes Foto">
            →
          </button>
        </div>
      </div>
    </dialog>
  )
}
