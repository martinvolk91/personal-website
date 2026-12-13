import type { Credit as CreditData } from '../types'

function sourceName(url: string): string {
  try {
    const host = new URL(url).hostname
    return host.endsWith('wikimedia.org') ? 'Wikimedia Commons' : host.replace(/^www\./, '')
  } catch {
    return 'Quelle'
  }
}

/** "Foto: Author · CC BY-SA 4.0 · Wikimedia Commons · bearbeitet" (the licences require attribution). */
export function Credit({ credit, className = '' }: { credit: CreditData; className?: string }) {
  const author = credit.author?.trim() || 'unbekannt'
  return (
    <p className={`credit ${className}`}>
      <span>Foto: {author}</span>
      {credit.license && (
        <>
          {' · '}
          {credit.license_url ? (
            <a href={credit.license_url} target="_blank" rel="noopener noreferrer">
              {credit.license}
            </a>
          ) : (
            <span>{credit.license}</span>
          )}
        </>
      )}
      {credit.source_url && (
        <>
          {' · '}
          <a href={credit.source_url} target="_blank" rel="noopener noreferrer">
            {sourceName(credit.source_url)}
          </a>
        </>
      )}
      {credit.modifications && (
        <>
          {' · '}
          <span title={`Änderungen: ${credit.modifications}`}>bearbeitet</span>
        </>
      )}
    </p>
  )
}
