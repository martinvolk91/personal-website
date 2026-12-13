import fs from 'node:fs'
import path from 'node:path'
import { type Locator, type Page, type TestInfo, expect, test } from '@playwright/test'

// ---------- Real catalogue (to know the right answers) ----------

const DATA_DIR = path.resolve(import.meta.dirname, '..', process.env.QUIZ_DATA_DIR || '../tools/car-catalogue/data/export')
interface Img {
  id: string
  class_id: string
  colour: string
  credit: { license_url?: string | null }
}
interface Cls {
  id: string
  make: string
  model: string
  generation?: string
  years?: string
}
const catalogue = JSON.parse(fs.readFileSync(path.join(DATA_DIR, 'catalogue.json'), 'utf8')) as {
  classes: Cls[]
  colours: Record<string, string>
  views: string[]
  images: Img[]
}
const imagesById = new Map(catalogue.images.map((i) => [i.id, i]))
const classesById = new Map(catalogue.classes.map((c) => [c.id, c]))
const label = (classId: string) => {
  const c = classesById.get(classId) as Cls
  return [c.make, c.model, c.generation].filter(Boolean).join(' ')
}

// ---------- Helpers ----------

const SHOT_DIR = process.env.SCREENSHOT_DIR || path.resolve(import.meta.dirname, '..', 'test-results', 'screenshots')

async function shot(page: Page, info: TestInfo, name: string, fullPage = false) {
  fs.mkdirSync(SHOT_DIR, { recursive: true })
  await page.screenshot({ path: path.join(SHOT_DIR, `${info.project.name}-${name}.png`), fullPage, animations: 'disabled' })
}

/** Collects console errors, page errors and requests to other origins. */
function watch(page: Page) {
  const problems: string[] = []
  page.on('console', (m) => {
    if (m.type() === 'error') problems.push(`console: ${m.text()}`)
  })
  page.on('pageerror', (e) => problems.push(`pageerror: ${e.message}`))
  page.on('request', (r) => {
    const url = new URL(r.url())
    if (url.protocol !== 'data:' && url.host !== 'localhost:4180') problems.push(`external request: ${r.url()}`)
  })
  page.on('requestfailed', (r) => problems.push(`request failed: ${r.url()} ${r.failure()?.errorText}`))
  return problems
}

const isPhone = (info: TestInfo) => info.project.name === 'phone'

async function tap(locator: Locator, info: TestInfo) {
  if (isPhone(info)) await locator.tap()
  else await locator.click()
}

/** The current question's image (from the frame's data-image-id), once decoded. */
async function currentImage(page: Page): Promise<Img> {
  const frame = page.locator('.quiz-body .frame').first()
  await expect(frame).toBeVisible()
  const id = (await frame.getAttribute('data-image-id')) as string
  const img = imagesById.get(id)
  expect(img, `image ${id} in catalogue`).toBeTruthy()
  return img as Img
}

async function waitForPhoto(page: Page) {
  // Loaded and decoded: the spinner is gone and the <img> has pixels.
  await expect(page.locator('.quiz-body .frame .spinner')).toHaveCount(0)
  await expect
    .poll(() => page.locator('.quiz-body .frame img').evaluate((el: HTMLImageElement) => el.complete && el.naturalWidth > 0))
    .toBe(true)
}

const rightOption = (page: Page, img: Img) => page.locator(`.options [data-class-id="${img.class_id}"]`)
const wrongOption = (page: Page, img: Img) =>
  page.locator(`.options button.option:not([data-class-id="${img.class_id}"]):not(:disabled)`).first()

async function goToStart(page: Page) {
  await page.goto('./')
  await expect(page.getByRole('heading', { name: 'Autoquiz' })).toBeVisible()
}

const modeCard = (page: Page, title: string) => page.getByRole('radio', { name: new RegExp(title) })
const startButton = (page: Page) => page.getByRole('button', { name: /^Starten/ })

/** Select a mode on the start screen, then press Start. */
async function startMode(page: Page, title: string, info: TestInfo) {
  await tap(modeCard(page, title), info)
  await expect(modeCard(page, title)).toHaveAttribute('aria-checked', 'true')
  await tap(startButton(page), info)
}

// ---------- Tests ----------

test.describe('Autoquiz', () => {
  let problems: string[]
  test.beforeEach(async ({ page }) => {
    problems = watch(page)
  })
  test.afterEach(async () => {
    expect(problems, 'no console errors, failed or external requests').toEqual([])
  })

  test('start screen, full-image round, summary and lifetime stats', async ({ page }, info) => {
    await goToStart(page)
    await expect(page.getByText('Fahrzeuge erkennen üben')).toBeVisible()
    await expect(page.locator('meta[name="robots"]')).toHaveAttribute('content', 'noindex, nofollow')
    await expect(page.getByRole('link', { name: 'Bildnachweise' })).toHaveAttribute('href', '/quiz/data/credits.html')
    await expect(page.getByRole('link', { name: 'Bildnachweise' })).toHaveAttribute('target', '_blank')
    await expect(page.getByRole('link', { name: 'Abmelden' })).toHaveAttribute('href', '/quiz/logout')
    await expect(page.getByRole('radio', { name: '10' })).toHaveAttribute('aria-checked', 'true')
    await expect(page.getByText('Noch keine Fragen beantwortet.')).toBeVisible()
    await shot(page, info, '01-start')
    await shot(page, info, '01-start-full', true)

    // Selecting a mode only selects it and shows its settings; Start starts.
    await expect(modeCard(page, 'Ganzes Bild')).toHaveAttribute('aria-checked', 'true')
    await expect(page.getByText('Anzeigedauer')).toHaveCount(0)
    await expect(page.getByText('Farbe auch abfragen')).toHaveCount(0)
    await expect(startButton(page)).toContainText('Ganzes Bild · 10 Fragen')
    await tap(modeCard(page, 'Kurz gezeigt'), info)
    await expect(page.getByRole('heading', { name: 'Autoquiz' })).toBeVisible()
    await expect(page.getByText('Anzeigedauer')).toBeVisible()
    await expect(page.getByText('Farbe auch abfragen')).toBeVisible()
    await expect(startButton(page)).toContainText('Kurz gezeigt · 10 Fragen · 2 s')
    await shot(page, info, '01b-start-flash-selected', true)
    await tap(modeCard(page, 'Detail-Zoom'), info)
    await expect(page.getByText('Anzeigedauer')).toHaveCount(0)
    await expect(modeCard(page, 'Kurz gezeigt')).toHaveAttribute('aria-checked', 'false')

    await startMode(page, 'Ganzes Bild', info)
    await expect(page.getByText('Frage 1 von 10')).toBeVisible()

    const seen = new Set<string>()
    for (let q = 0; q < 10; q++) {
      await expect(page.getByText(`Frage ${q + 1} von 10`)).toBeVisible()
      await waitForPhoto(page)
      const img = await currentImage(page)
      expect(seen.has(img.id), 'no repeats within a round').toBe(false)
      seen.add(img.id)
      await expect(page.locator('.options button.option')).toHaveCount(4)
      // The <picture> offers AVIF first; Chromium picks it.
      expect(await page.locator('.quiz-body .frame img').evaluate((el: HTMLImageElement) => el.currentSrc)).toMatch(/\.avif$/)
      if (q === 0) {
        // The next question's photo is preloaded.
        await expect
          .poll(() => page.locator('.preload img').evaluate((el: HTMLImageElement) => el.complete && el.naturalWidth > 0))
          .toBe(true)
        await shot(page, info, '02-full-question')
      }
      const answerRight = q % 2 === 0
      if (isPhone(info)) {
        await (answerRight ? rightOption(page, img) : wrongOption(page, img)).tap()
      } else {
        // Desktop: keys 1–4 pick the option.
        const ids = await page.locator('.options button.option').evaluateAll((els) => els.map((e) => e.getAttribute('data-class-id')))
        const idx = answerRight ? ids.indexOf(img.class_id) : ids.findIndex((id) => id !== img.class_id)
        await page.keyboard.press(String(idx + 1))
      }
      const feedback = page.locator('.feedback')
      await expect(feedback).toBeVisible()
      if (answerRight) await expect(feedback.getByRole('heading')).toHaveText(/Richtig!/)
      else await expect(feedback.getByRole('heading')).toHaveText(/Leider falsch – richtig ist:/)
      await expect(feedback.locator('.feedback-model')).toContainText(label(img.class_id))
      await expect(feedback).toContainText(catalogue.colours[img.colour] as string)
      if (img.credit.license_url) await expect(feedback.locator(`.credit a[href="${img.credit.license_url}"]`)).toBeVisible()
      if (q === 1) await shot(page, info, '03-full-feedback-wrong')
      if (q === 0) await shot(page, info, '03-full-feedback-right')
      await expect(page.getByTestId('score')).toHaveText(`${Math.floor(q / 2) + 1} richtig`)
      const next = page.getByRole('button', { name: q === 9 ? 'Zur Auswertung' : 'Weiter' })
      if (isPhone(info)) await next.tap()
      else await page.keyboard.press('Enter')
    }

    // Summary
    await expect(page.getByRole('heading', { name: 'Runde beendet' })).toBeVisible()
    await expect(page.getByTestId('round-score')).toContainText('5 von 10 richtig')
    await expect(page.getByTestId('round-score')).toContainText('50 %')
    await expect(page.locator('.mistake')).toHaveCount(5)
    await expect(page.locator('.mistake').first()).toContainText('Richtig:')
    await expect(page.locator('.mistake img').first()).toBeVisible()
    await shot(page, info, '04-summary')
    await shot(page, info, '04-summary-full', true)

    // Lifetime stats were saved
    await tap(page.getByRole('button', { name: 'Zur Auswahl' }), info)
    await expect(page.getByTestId('lifetime-total')).toHaveText('Bisher 10 Fragen, 50 % richtig')
    await tap(page.getByText('Nach Modell'), info)
    await expect(page.locator('.stats .bars li').first()).toBeVisible()
    await shot(page, info, '05-start-with-stats', true)
    await page.reload()
    await expect(page.getByTestId('lifetime-total')).toHaveText('Bisher 10 Fragen, 50 % richtig')
    await tap(page.getByRole('button', { name: 'Statistik zurücksetzen' }), info)
    await tap(page.getByRole('button', { name: 'Ja, zurücksetzen' }), info)
    await expect(page.getByText('Noch keine Fragen beantwortet.')).toBeVisible()
  })

  test('"Kurz gezeigt" hides the photo after N seconds and asks the colour', async ({ page }, info) => {
    await goToStart(page)
    await tap(modeCard(page, 'Kurz gezeigt'), info)
    // Custom duration 1.5 s, colour on; both remembered, like the mode.
    const custom = page.getByLabel(/Eigene Anzeigedauer/)
    await custom.fill('1.5')
    await custom.blur()
    await tap(page.getByText('Farbe auch abfragen'), info)
    await page.reload()
    await expect(page.getByLabel(/Eigene Anzeigedauer/)).toHaveValue('1.5')
    await expect(page.getByRole('checkbox')).toBeChecked()
    await expect(modeCard(page, 'Kurz gezeigt')).toHaveAttribute('aria-checked', 'true')
    await expect(startButton(page)).toContainText('Kurz gezeigt · 10 Fragen · 1,5 s · mit Farbe')

    await tap(startButton(page), info)
    await expect(page.getByText('Das Foto wird 1,5 s lang gezeigt.')).toBeVisible()
    await expect(page.locator('.options')).toHaveCount(0)
    await shot(page, info, '06-flash-ready')

    for (let q = 0; q < 2; q++) {
      await waitForPhoto(page)
      const img = await currentImage(page)
      // Record data-phase changes with timestamps inside the page.
      await page.evaluate(() => {
        const frame = document.querySelector('.quiz-body .frame') as HTMLElement
        const log: [string, number][] = [[frame.dataset.phase ?? '', performance.now()]]
        ;(window as unknown as { quizPhases: typeof log }).quizPhases = log
        new MutationObserver(() => log.push([frame.dataset.phase ?? '', performance.now()])).observe(frame, {
          attributes: true,
          attributeFilter: ['data-phase'],
        })
      })
      if (q === 0) await tap(page.getByRole('button', { name: 'Bereit?' }), info)
      // Later questions start with a short countdown on their own.
      const photo = page.locator('.quiz-body .frame img.photo')
      await expect(page.locator('.quiz-body .frame')).toHaveAttribute('data-phase', 'showing')
      await expect(photo).toBeVisible()
      if (q === 0) await shot(page, info, '07-flash-showing')
      await expect(page.locator('.quiz-body .frame')).toHaveAttribute('data-phase', 'hidden', { timeout: 5000 })
      await expect(photo).toBeHidden()
      const phases = await page.evaluate(() => (window as unknown as { quizPhases: [string, number][] }).quizPhases)
      const shown = phases.find((p) => p[0] === 'showing')?.[1] as number
      const hidden = phases.find((p) => p[0] === 'hidden')?.[1] as number
      const ms = hidden - shown
      info.annotations.push({ type: 'flash-duration', description: `${ms.toFixed(0)} ms (expected 1500)` })
      expect(ms).toBeGreaterThanOrEqual(1480)
      expect(ms).toBeLessThan(1500 + 250)
      if (q === 1) expect(phases.some((p) => p[0] === 'countdown')).toBe(true)

      // Options only after the photo is hidden.
      await expect(page.locator('.options button.option')).toHaveCount(4)
      if (q === 0) await shot(page, info, '08-flash-hidden-options')
      await tap(q === 0 ? rightOption(page, img) : wrongOption(page, img), info)

      // Colour step: all colour codes with German names and swatches.
      const colours = page.locator('.colours button.colour')
      await expect(colours).toHaveCount(Object.keys(catalogue.colours).length)
      await expect(page.locator('.colours')).toContainText('Mehrfärbig')
      await expect(page.locator('.colours')).toContainText('Grau / Silber')
      if (q === 0) await shot(page, info, '09-flash-colour')
      const wrongColour = Object.keys(catalogue.colours).find((c) => c !== img.colour) as string
      await tap(page.locator(`.colours [data-colour="${q === 0 ? wrongColour : img.colour}"]`), info)

      const feedback = page.locator('.feedback')
      await expect(feedback).toBeVisible()
      await expect(photo).toBeVisible() // shown again with the feedback
      if (q === 0) {
        await expect(feedback.getByRole('heading')).toHaveText(/Richtig!/)
        await expect(feedback).toContainText(`Farbe leider falsch – richtig ist: ${catalogue.colours[img.colour]}`)
        await shot(page, info, '10-flash-feedback')
      } else {
        await expect(feedback.getByRole('heading')).toHaveText(/Leider falsch/)
        await expect(feedback).toContainText(`Farbe richtig: ${catalogue.colours[img.colour]}`)
      }
      await tap(page.getByRole('button', { name: 'Weiter' }), info)
    }

    await tap(page.getByRole('button', { name: 'Beenden' }), info)
    await expect(page.getByRole('heading', { name: 'Runde beendet' })).toBeVisible()
    await expect(page.getByTestId('round-score')).toContainText('1 von 2 richtig')
    await expect(page.getByTestId('round-score')).toContainText('Farbe: 1 von 2 richtig')
    await expect(page.locator('.mistake')).toHaveCount(2)
    await shot(page, info, '11-flash-summary', true)
  })

  test('"Detail-Zoom" zooms out on a wrong answer and scores 4/3/2/1', async ({ page }, info) => {
    await goToStart(page)
    await startMode(page, 'Detail-Zoom', info)
    const photo = page.locator('.quiz-body .frame img.photo')
    const transform = () => photo.evaluate((el: HTMLImageElement) => el.style.transform)
    const scale = async () => Number(/scale\(([\d.]+)\)/.exec(await transform())?.[1])

    // Question 1: one wrong answer, then right → 3 points.
    await waitForPhoto(page)
    let img = await currentImage(page)
    // Uses the largest rendition.
    expect(await photo.evaluate((el: HTMLImageElement) => el.currentSrc)).toMatch(/-(1280|\d{3,4})\.avif$/)
    await expect(page.locator('.zoom-stage')).toContainText('Stufe 1 von 4 · 4 Punkte möglich')
    const s0 = await scale()
    expect(s0).toBeGreaterThan(1.2)
    await shot(page, info, '12-zoom-stage0')

    const wrong = wrongOption(page, img)
    const wrongId = await wrong.getAttribute('data-class-id')
    await tap(wrong, info)
    const wrongBtn = page.locator(`.options [data-class-id="${wrongId}"]`)
    await expect(wrongBtn).toBeDisabled()
    await expect(wrongBtn).toHaveClass(/option-wrong/)
    await expect(page.locator('.zoom-stage')).toContainText('Stufe 2 von 4 · 3 Punkte möglich')
    const s1 = await scale()
    expect(s1, 'zoomed out one stage').toBeLessThan(s0)
    expect(s1).toBeGreaterThan(1)
    await page.waitForTimeout(700) // let the 600 ms transition finish for the screenshot
    await shot(page, info, '13-zoom-stage1-after-wrong')

    await tap(rightOption(page, img), info)
    await expect(page.locator('.feedback')).toBeVisible()
    await expect(page.locator('.feedback')).toContainText('+3 Punkte')
    expect(await transform()).toBe('scale(1) translate(0%, 0%)')
    await expect(page.getByTestId('score')).toHaveText('3 Punkte')
    await shot(page, info, '14-zoom-feedback')
    await tap(page.getByRole('button', { name: 'Weiter' }), info)

    // Question 2: wrong until only the right answer is left → revealed, 0 points.
    await expect(page.getByText('Frage 2 von 10')).toBeVisible()
    await waitForPhoto(page)
    img = await currentImage(page)
    for (let i = 0; i < 3; i++) await tap(wrongOption(page, img), info)
    await expect(page.locator('.feedback')).toBeVisible()
    await expect(page.locator('.feedback-title')).toContainText('Leider falsch – richtig ist:')
    await expect(page.locator('.feedback')).toContainText('0 Punkte')
    await expect(page.locator('.feedback-model')).toContainText(label(img.class_id))
    await expect(page.getByTestId('score')).toHaveText('3 Punkte')
    await shot(page, info, '15-zoom-revealed')
    await tap(page.getByRole('button', { name: 'Weiter' }), info)

    // Question 3: right at once → 4 points.
    await expect(page.getByText('Frage 3 von 10')).toBeVisible()
    await waitForPhoto(page)
    img = await currentImage(page)
    await tap(rightOption(page, img), info)
    await expect(page.locator('.feedback')).toContainText('+4 Punkte')
    await expect(page.getByTestId('score')).toHaveText('7 Punkte')

    await tap(page.getByRole('button', { name: 'Beenden' }), info)
    await expect(page.getByTestId('round-score')).toContainText('7 von 12 Punkten')
    await expect(page.getByTestId('round-score')).toContainText('2 von 3 erkannt')
    await shot(page, info, '16-zoom-summary', true)
  })

  test('"Detail-Zoom" starts on the first/second entry of `details` when the catalogue has them', async ({ page }, info) => {
    // Same catalogue, plus car_box and two identical detail boxes per image.
    const withDetails = {
      ...catalogue,
      images: catalogue.images.map((i) => ({
        ...i,
        car_box: [0.1, 0.1, 0.9, 0.9],
        details: [0, 1].map(() => ({ kind: 'grille', box: [0.45, 0.45, 0.55, 0.55], score: 0.9, source: 'detector' })),
      })),
    }
    await page.route('**/quiz/data/catalogue.json', (r) => r.fulfill({ json: withDetails }))
    await goToStart(page)
    await startMode(page, 'Detail-Zoom', info)
    await waitForPhoto(page)
    // 0.1 wide box, padded by 35 % per side = 0.17, raised to the minimum 0.25, centred.
    const photo = page.locator('.quiz-body .frame img.photo')
    expect(await photo.evaluate((el: HTMLImageElement) => el.style.transform)).toBe('scale(4) translate(-37.5%, -37.5%)')
    const img = await currentImage(page)
    await tap(wrongOption(page, img), info)
    // Stage 1: t = 0.4 → size 0.25 + 0.75 * 0.4 = 0.55, x1 = 0.375 * 0.6 = 0.225.
    expect(await photo.evaluate((el: HTMLImageElement) => el.style.transform)).toBe('scale(1.8182) translate(-22.5%, -22.5%)')
  })

  test('"Modelle ansehen" gallery with lightbox and credit', async ({ page }, info) => {
    await goToStart(page)
    await tap(page.getByRole('button', { name: /Modelle ansehen/ }), info)
    await expect(page.getByRole('heading', { name: 'Modelle ansehen' })).toBeVisible()
    for (const c of catalogue.classes) await expect(page.getByRole('heading', { level: 2, name: label(c.id), exact: true })).toBeVisible()
    await expect(page.getByRole('heading', { level: 2, name: 'Škoda Octavia IV' })).toBeVisible()
    await expect(page.getByText('Auch: VW Golf 7, Golf 7').first()).toBeVisible()
    await expect(page.getByRole('heading', { level: 3, name: /Schräg vorne/ }).first()).toBeVisible()
    await expect(page.locator('.thumb')).toHaveCount(catalogue.images.length)
    await page.waitForTimeout(500)
    await shot(page, info, '17-gallery')

    await tap(page.locator('.thumb').first(), info)
    const dialog = page.getByRole('dialog')
    await expect(dialog).toBeVisible()
    await expect(dialog.locator('.credit')).toContainText('Foto:')
    await expect(dialog).toContainText(label(catalogue.classes[0]!.id))
    await expect
      .poll(() => dialog.locator('img').evaluate((el: HTMLImageElement) => el.complete && el.naturalWidth > 0))
      .toBe(true)
    await shot(page, info, '18-gallery-lightbox')
    await tap(dialog.getByRole('button', { name: 'Nächstes Foto' }), info)
    await expect(dialog).toContainText('Foto 2 von')
    await page.keyboard.press('Escape')
    await expect(dialog).toBeHidden()

    // Jump to a model via the chips.
    await tap(page.locator('.chip', { hasText: 'BMW' }), info)
    await expect(page.getByRole('heading', { level: 2, name: /BMW 3er/ })).toBeInViewport()
    await tap(page.getByRole('button', { name: /Zur Auswahl/ }), info)
    await expect(page.getByRole('heading', { name: 'Autoquiz' })).toBeVisible()
  })

  test('dark mode uses the dark palette', async ({ page }, info) => {
    await page.emulateMedia({ colorScheme: 'dark' })
    await goToStart(page)
    expect(await page.evaluate(() => getComputedStyle(document.body).backgroundColor)).toBe('rgb(18, 20, 23)')
    await shot(page, info, '20-dark-start')
    await startMode(page, 'Ganzes Bild', info)
    await waitForPhoto(page)
    const img = await currentImage(page)
    await shot(page, info, '21-dark-question')
    await tap(wrongOption(page, img), info)
    await expect(page.locator('.feedback')).toBeVisible()
    await shot(page, info, '22-dark-feedback')
  })
})

test.describe('Errors', () => {
  test('catalogue load failure shows a German error with "Neu laden"', async ({ page }, info) => {
    await page.route('**/quiz/data/catalogue.json', (r) => r.fulfill({ status: 500, body: 'boom' }))
    await page.goto('./')
    await expect(page.getByText('Der Fragenkatalog konnte nicht geladen werden.')).toBeVisible()
    await expect(page.getByText('Der Server antwortet mit Fehler 500.')).toBeVisible()
    await expect(page.getByRole('button', { name: 'Neu laden' })).toBeVisible()
    await shot(page, info, '19-error')
    await page.unroute('**/quiz/data/catalogue.json')
    await page.getByRole('button', { name: 'Neu laden' }).click()
    await expect(page.getByRole('heading', { name: 'Autoquiz' })).toBeVisible()
    await expect(modeCard(page, 'Ganzes Bild')).toBeVisible()
  })

  test('a photo that fails to load can be skipped; an expired session goes to the login page', async ({ page }) => {
    await page.route('**/quiz/data/img/**', (r) => r.fulfill({ status: 404, body: '' }))
    await goToStart(page)
    await modeCard(page, 'Ganzes Bild').click()
    await startButton(page).click()
    await expect(page.getByText('Das Foto konnte nicht geladen werden.')).toBeVisible()
    await page.getByRole('button', { name: 'Frage überspringen' }).click()
    await expect(page.getByText('Frage 2 von 10')).toBeVisible()
    await expect(page.getByText('Das Foto konnte nicht geladen werden.')).toBeVisible()
    // Session expired: images and the catalogue answer 401.
    await page.route('**/quiz/data/catalogue.json', (r) => r.fulfill({ status: 401, body: '' }))
    await page.route('**/quiz/login', (r) => r.fulfill({ status: 200, contentType: 'text/html', body: '<p>Login</p>' }))
    await page.getByRole('button', { name: 'Frage überspringen' }).click()
    await page.waitForURL('**/quiz/login')
  })

  test('401 sends the user to the login page', async ({ page }) => {
    await page.route('**/quiz/data/catalogue.json', (r) => r.fulfill({ status: 401, body: '' }))
    await page.route('**/quiz/login', (r) => r.fulfill({ status: 200, contentType: 'text/html', body: '<p>Login</p>' }))
    await page.goto('./')
    await page.waitForURL('**/quiz/login')
  })
})
