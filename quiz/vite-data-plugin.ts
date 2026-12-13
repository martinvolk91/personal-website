// Serves the quiz data (catalogue.json, credits.html, img/*) under <base>data/
// for `vite` (dev) and `vite preview`. In production Caddy serves these files.
//
// The directory comes from QUIZ_DATA_DIR (relative paths are resolved against
// this folder), default ../tools/car-catalogue/data/export.
import fs from 'node:fs'
import path from 'node:path'
import type { IncomingMessage, ServerResponse } from 'node:http'
import type { Connect, Plugin } from 'vite'

const MIME: Record<string, string> = {
  '.json': 'application/json; charset=utf-8',
  '.html': 'text/html; charset=utf-8',
  '.avif': 'image/avif',
  '.webp': 'image/webp',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.png': 'image/png',
  '.svg': 'image/svg+xml',
  '.css': 'text/css; charset=utf-8',
  '.txt': 'text/plain; charset=utf-8',
}

/**
 * Maps a URL path below the data prefix to a file inside root, or returns null
 * if the path is malformed or would leave root (path traversal, symlinks).
 */
export function resolveDataFile(root: string, relUrlPath: string): string | null {
  let rel: string
  try {
    rel = decodeURIComponent(relUrlPath)
  } catch {
    return null
  }
  if (rel === '' || rel.includes('\0') || rel.includes('\\')) return null
  const segments = rel.split('/')
  if (segments.some((s) => s === '..' || s === '.' || s.startsWith('.'))) return null
  const realRoot = fs.realpathSync(root)
  const candidate = path.resolve(realRoot, ...segments)
  if (!candidate.startsWith(realRoot + path.sep)) return null
  let real: string
  try {
    real = fs.realpathSync(candidate)
  } catch {
    return null
  }
  if (!real.startsWith(realRoot + path.sep)) return null
  return real
}

function send(res: ServerResponse, status: number, text: string) {
  res.statusCode = status
  res.setHeader('Content-Type', 'text/plain; charset=utf-8')
  res.end(text)
}

export function quizDataPlugin(): Plugin {
  let middleware: Connect.NextHandleFunction | null = null

  const create = (base: string, configDir: string): Connect.NextHandleFunction => {
    const dataDir = path.resolve(configDir, process.env.QUIZ_DATA_DIR || '../tools/car-catalogue/data/export')
    const prefix = `${base.replace(/\/?$/, '/')}data/`
    let warned = false
    return (req: IncomingMessage, res: ServerResponse, next: Connect.NextFunction) => {
      const url = req.url ?? ''
      const pathname = url.split('?')[0] ?? ''
      if (!pathname.startsWith(prefix)) return next()
      if (req.method !== 'GET' && req.method !== 'HEAD') {
        res.setHeader('Allow', 'GET, HEAD')
        return send(res, 405, 'Method Not Allowed')
      }
      if (!fs.existsSync(dataDir)) {
        if (!warned) {
          console.warn(`[quiz-data] data directory not found: ${dataDir} (set QUIZ_DATA_DIR)`)
          warned = true
        }
        return send(res, 404, 'Not Found')
      }
      const file = resolveDataFile(dataDir, pathname.slice(prefix.length))
      if (!file) return send(res, 404, 'Not Found')
      let stat: fs.Stats
      try {
        stat = fs.statSync(file)
      } catch {
        return send(res, 404, 'Not Found')
      }
      if (!stat.isFile()) return send(res, 404, 'Not Found')
      const ext = path.extname(file).toLowerCase()
      res.statusCode = 200
      res.setHeader('Content-Type', MIME[ext] ?? 'application/octet-stream')
      res.setHeader('Content-Length', String(stat.size))
      res.setHeader('X-Content-Type-Options', 'nosniff')
      // Image files are content-addressed; the catalogue must always revalidate.
      res.setHeader('Cache-Control', ext === '.json' || ext === '.html' ? 'no-cache' : 'public, max-age=31536000, immutable')
      if (req.method === 'HEAD') return res.end()
      fs.createReadStream(file)
        .on('error', () => res.destroy())
        .pipe(res)
    }
  }

  return {
    name: 'quiz-data',
    configResolved(config) {
      middleware = create(config.base, path.dirname(config.configFile ?? path.join(config.root, 'vite.config.ts')))
    },
    configureServer(server) {
      if (middleware) server.middlewares.use(middleware)
    },
    configurePreviewServer(server) {
      if (middleware) server.middlewares.use(middleware)
    },
  }
}
