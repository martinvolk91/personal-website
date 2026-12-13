import fs from 'node:fs'
import os from 'node:os'
import path from 'node:path'
import { afterAll, beforeAll, describe, expect, it } from 'vitest'
import { resolveDataFile } from './vite-data-plugin.ts'

// Layout (tmp is realpath'd, since os.tmpdir() may itself be a symlink):
//   tmp/data/catalogue.json, tmp/data/img/a.avif, tmp/data/.env
//   tmp/data/inside-link -> data/catalogue.json
//   tmp/data/escape-file -> tmp/secret.txt
//   tmp/data/escape-dir  -> tmp/data-evil   (sibling whose name starts with "data")
//   tmp/data-evil/secret.txt, tmp/secret.txt
//   tmp/root-link -> data
let tmp: string
let root: string

beforeAll(() => {
  tmp = fs.realpathSync(fs.mkdtempSync(path.join(os.tmpdir(), 'quiz-data-test-')))
  root = path.join(tmp, 'data')
  fs.mkdirSync(path.join(root, 'img'), { recursive: true })
  fs.mkdirSync(path.join(tmp, 'data-evil'))
  fs.writeFileSync(path.join(root, 'catalogue.json'), '{}')
  fs.writeFileSync(path.join(root, 'img', 'a.avif'), 'img')
  fs.writeFileSync(path.join(root, '.env'), 'SECRET=1')
  fs.writeFileSync(path.join(tmp, 'secret.txt'), 'secret')
  fs.writeFileSync(path.join(tmp, 'data-evil', 'secret.txt'), 'secret')
  fs.symlinkSync(path.join(root, 'catalogue.json'), path.join(root, 'inside-link'))
  fs.symlinkSync(path.join(tmp, 'secret.txt'), path.join(root, 'escape-file'))
  fs.symlinkSync('../data-evil', path.join(root, 'escape-dir'))
  fs.symlinkSync(root, path.join(tmp, 'root-link'))
})

afterAll(() => {
  fs.rmSync(tmp, { recursive: true, force: true })
})

describe('resolveDataFile', () => {
  it('maps paths to files inside the root', () => {
    expect(resolveDataFile(root, 'catalogue.json')).toBe(path.join(root, 'catalogue.json'))
    expect(resolveDataFile(root, 'img/a.avif')).toBe(path.join(root, 'img', 'a.avif'))
    expect(resolveDataFile(root, 'img%2Fa.avif')).toBe(path.join(root, 'img', 'a.avif'))
  })

  it('follows symlinks that stay inside the root, and a symlinked root', () => {
    expect(resolveDataFile(root, 'inside-link')).toBe(path.join(root, 'catalogue.json'))
    expect(resolveDataFile(path.join(tmp, 'root-link'), 'img/a.avif')).toBe(path.join(root, 'img', 'a.avif'))
  })

  it.each([
    ['parent directory', '../secret.txt'],
    ['parent in the middle', 'img/../../secret.txt'],
    ['parent that would stay inside', 'img/../catalogue.json'],
    ['encoded parent', '%2e%2e/secret.txt'],
    ['encoded slash', '..%2Fsecret.txt'],
    ['sibling with the same prefix', '../data-evil/secret.txt'],
    ['dot segment', './catalogue.json'],
    ['dotfile', '.env'],
    ['backslash', '..\\secret.txt'],
    ['NUL byte', 'catalogue.json%00.png'],
    ['malformed encoding', 'img/%E0%A4%A'],
    ['empty path', ''],
    ['missing file', 'img/missing.avif'],
    ['absolute-looking path', '/etc/passwd'],
    ['symlink to a file outside', 'escape-file'],
    ['symlinked directory outside', 'escape-dir/secret.txt'],
  ])('rejects %s (%s)', (_, rel) => {
    expect(resolveDataFile(root, rel)).toBeNull()
  })
})
