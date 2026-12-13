import { describe, expect, it } from 'vitest'
import {
  CatalogueError,
  classLabel,
  classMap,
  colourSwatch,
  normaliseCatalogue,
  renditions,
  resolveUrl,
  sanitizeBox,
  viewName,
} from './catalogue'
import { CLASSES, makeCatalogue, makeClass, makeImage } from './testFixtures'

describe('classLabel', () => {
  it('joins make, model and generation', () => {
    expect(CLASSES.map(classLabel)).toEqual([
      'Volkswagen Golf VII',
      'Volkswagen Golf VIII',
      'Volkswagen Polo VI',
      'Škoda Octavia IV',
      'BMW 3er G20/G21',
    ])
  })

  it('leaves out a missing or blank generation', () => {
    expect(classLabel({ make: 'Tesla', model: 'Model 3' })).toBe('Tesla Model 3')
    expect(classLabel({ make: ' Tesla ', model: 'Model Y', generation: '  ' })).toBe('Tesla Model Y')
  })
})

describe('viewName', () => {
  it('names the views in German and passes unknown ones through', () => {
    expect(['front', 'front34', 'side', 'rear34', 'rear', 'interior'].map(viewName)).toEqual([
      'Front',
      'Schräg vorne',
      'Seite',
      'Schräg hinten',
      'Heck',
      'interior',
    ])
  })
})

describe('colourSwatch', () => {
  it('gives unknown colour codes a neutral grey', () => {
    expect(colourSwatch('SCH')).toBe('#111214')
    expect(colourSwatch('XYZ')).toBe('#888')
  })
})

describe('sanitizeBox', () => {
  it('keeps valid boxes and clamps them into 0–1', () => {
    expect(sanitizeBox([0.1, 0.2, 0.3, 0.4])).toEqual([0.1, 0.2, 0.3, 0.4])
    expect(sanitizeBox([-0.1, 0.2, 1.3, 0.8])).toEqual([0, 0.2, 1, 0.8])
  })

  it.each([
    ['null', null],
    ['an object', { x1: 0 }],
    ['three numbers', [0, 0, 1]],
    ['a string inside', [0, '0', 1, 1]],
    ['NaN', [0, NaN, 1, 1]],
    ['swapped corners', [0.5, 0.2, 0.3, 0.4]],
    ['zero width', [0.3, 0.2, 0.3, 0.4]],
    ['entirely outside', [1.2, 0, 1.5, 0.5]],
  ])('rejects %s', (_, v) => {
    expect(sanitizeBox(v)).toBeNull()
  })
})

describe('normaliseCatalogue', () => {
  it('accepts a valid catalogue and keeps its images', () => {
    const raw = makeCatalogue(CLASSES, { 'vw-golf-7': 2, 'bmw-3-g20': 3 })
    const cat = normaliseCatalogue(raw)
    expect(cat.images.map((i) => i.id)).toEqual(raw.images.map((i) => i.id))
    expect(cat.version).toBe(1)
    expect(classMap(cat).get('bmw-3-g20')?.model).toBe('3er')
  })

  it('drops classes without images', () => {
    const cat = normaliseCatalogue(makeCatalogue(CLASSES, { 'vw-golf-7': 2, 'bmw-3-g20': 3 }))
    expect(cat.classes.map((c) => c.id)).toEqual(['vw-golf-7', 'bmw-3-g20'])
  })

  it('drops images with an unknown class, no files or no size', () => {
    const raw = makeCatalogue(CLASSES, { 'vw-golf-7': 1, 'bmw-3-g20': 1 })
    raw.images.push(
      makeImage('ghost', 'audi-a4'),
      makeImage('nofiles', 'vw-golf-7', { files: {} }),
      makeImage('emptyformat', 'vw-golf-7', { files: { avif: {} } }),
      makeImage('nosize', 'vw-golf-7', { width: 0 }),
    )
    expect(normaliseCatalogue(raw).images.map((i) => i.id)).toEqual(['vw-golf-7#0', 'bmw-3-g20#0'])
  })

  it('sanitises car_box and details', () => {
    const raw = makeCatalogue(CLASSES, { 'bmw-3-g20': 1 })
    raw.images.push(
      makeImage('boxed', 'vw-golf-7', {
        car_box: [-0.05, 0.1, 1.2, 0.9],
        details: [
          { kind: 'headlight', box: [0.6, 0.4, 0.8, 1.1], score: 0.9 },
          { kind: 'wheel', box: [0.8, 0.4, 0.6, 0.5] },
          null as never,
        ],
      }),
      makeImage('badbox', 'vw-golf-7', { car_box: [0, 0, 'x', 1] as never, details: [{ kind: 'wheel', box: [2, 2, 3, 3] }] }),
    )
    const [, boxed, badbox] = normaliseCatalogue(raw).images
    expect(boxed?.car_box).toEqual([0, 0.1, 1, 0.9])
    expect(boxed?.details).toEqual([{ kind: 'headlight', box: [0.6, 0.4, 0.8, 1], score: 0.9 }])
    expect(badbox?.car_box).toBeNull()
    expect(badbox?.details).toBeNull()
  })

  it.each([
    ['null', null],
    ['a string', 'catalogue'],
    ['no classes', { images: [] }],
    ['images not an array', { classes: CLASSES, images: {} }],
    ['only one usable class', makeCatalogue(CLASSES, { 'vw-golf-7': 5 })],
    ['no images', makeCatalogue(CLASSES, {})],
    ['malformed classes only', { ...makeCatalogue(CLASSES, { 'vw-golf-7': 1, 'bmw-3-g20': 1 }), classes: [null, { id: 'vw-golf-7' }] }],
  ])('throws CatalogueError for %s', (_, raw) => {
    expect(() => normaliseCatalogue(raw)).toThrow(CatalogueError)
  })

  it('fills in defaults for missing colours and views', () => {
    const { colours: _c, views: _v, ...raw } = makeCatalogue([makeClass('a', 'A'), makeClass('b', 'B')], { a: 1, b: 1 })
    const cat = normaliseCatalogue(raw)
    expect(cat.colours).toEqual({})
    expect(cat.views).toEqual(['front', 'front34', 'side', 'rear34', 'rear'])
  })
})

describe('renditions and resolveUrl', () => {
  const img = makeImage('a', 'vw-golf-7', {
    files: { avif: { '320': 'img/a-320.avif', '1280': 'img/a-1280.avif', '640': 'img/a-640.avif', bogus: 'img/x.avif', '100': '' } },
  })

  it('lists one format widest first, resolved against the catalogue URL', () => {
    expect(renditions(img, 'avif', '/quiz/data/catalogue.json')).toEqual([
      { width: 1280, url: '/quiz/data/img/a-1280.avif' },
      { width: 640, url: '/quiz/data/img/a-640.avif' },
      { width: 320, url: '/quiz/data/img/a-320.avif' },
    ])
    expect(renditions(img, 'webp', '/quiz/data/catalogue.json')).toEqual([])
  })

  it('resolves root-relative and absolute catalogue URLs', () => {
    expect(resolveUrl('img/a.avif', '/quiz/data/catalogue.json')).toBe('/quiz/data/img/a.avif')
    expect(resolveUrl('img/a.avif?v=2', '/quiz/data/catalogue.json')).toBe('/quiz/data/img/a.avif?v=2')
    expect(resolveUrl('img/a.avif', 'https://cdn.example.org/data/catalogue.json')).toBe('https://cdn.example.org/data/img/a.avif')
    expect(resolveUrl('https://elsewhere.example/b.webp', '/quiz/data/catalogue.json')).toBe('https://elsewhere.example/b.webp')
    expect(resolveUrl('', '/quiz/data/catalogue.json')).toBe('')
  })
})
