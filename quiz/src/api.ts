import { CATALOGUE_URL, LOGIN_URL } from './config'
import { CatalogueError, normaliseCatalogue } from './lib/catalogue'
import type { Catalogue } from './types'

/** Thrown when the user is being sent to the login page. */
export class RedirectingToLogin extends Error {}

export class LoadError extends Error {
  readonly detail?: string
  constructor(message: string, detail?: string) {
    super(message)
    this.detail = detail
  }
}

function goToLogin(): never {
  window.location.assign(LOGIN_URL)
  throw new RedirectingToLogin()
}

function isLoginRedirect(res: Response): boolean {
  if (!res.redirected || !res.url) return false
  try {
    return new URL(res.url).pathname.startsWith(LOGIN_URL)
  } catch {
    return false
  }
}

export async function loadCatalogue(signal?: AbortSignal): Promise<Catalogue> {
  let res: Response
  try {
    res = await fetch(CATALOGUE_URL, { cache: 'no-cache', credentials: 'same-origin', headers: { Accept: 'application/json' }, signal })
  } catch (e) {
    if ((e as Error).name === 'AbortError') throw e
    throw new LoadError('Keine Verbindung zum Server.', String(e))
  }
  if (res.status === 401 || isLoginRedirect(res)) goToLogin()
  if (!res.ok) throw new LoadError(`Der Server antwortet mit Fehler ${res.status}.`)
  let raw: unknown
  try {
    raw = await res.json()
  } catch (e) {
    throw new LoadError('Der Fragenkatalog ist beschädigt.', String(e))
  }
  try {
    return normaliseCatalogue(raw)
  } catch (e) {
    if (e instanceof CatalogueError) throw new LoadError('Der Fragenkatalog ist unvollständig.', e.message)
    throw e
  }
}

/**
 * Called when an image fails to load: if the session has expired, the server
 * answers 401 and we go to the login page. Returns normally otherwise.
 */
export async function checkSession(): Promise<void> {
  try {
    const res = await fetch(CATALOGUE_URL, { method: 'HEAD', cache: 'no-store', credentials: 'same-origin' })
    if (res.status === 401 || isLoginRedirect(res)) goToLogin()
  } catch (e) {
    if (e instanceof RedirectingToLogin) throw e
    /* offline: nothing to do */
  }
}
