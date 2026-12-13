# Autoquiz

"Fahrzeuge erkennen üben": a small private quiz for learning to recognise car
makes and models quickly. It is a single-page app (Vite + React + TypeScript,
plain CSS, no router), served at `https://martinvolk.me/quiz/` behind a password
login. Caddy and a separate login service handle the login, not this app. The
UI is German. It loads nothing from other origins (no CDNs, fonts or
analytics), so it works under
`default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'`.

## Run

Node 22.12 or newer.

```
npm ci
npm run dev        # http://localhost:5180/quiz/  (hot reload)
npm run build      # type-check (tsc -b) and build to dist/
npm run preview    # serve dist/ at http://localhost:4180/quiz/
npm run lint       # oxlint
npm test           # vitest unit tests (src/lib/*.test.ts, vite-data-plugin.test.ts)
npm run test:e2e   # Playwright, headless Chromium, phone 390x844 + desktop 1280x800
```

For the end-to-end tests, run `npx playwright install chromium` once. They
build the app and start `vite preview` themselves (or reuse a server already on
port 4180), then play rounds against the real local data. Screenshots go to
`$SCREENSHOT_DIR` (default `test-results/screenshots`).

`dist/` is the whole app: deploy it at `/quiz/` (`base` is `/quiz/`).

## Data

The app reads `data/catalogue.json` relative to its base, so `/quiz/data/catalogue.json`,
and the photos under `/quiz/data/img/`. Image paths in the JSON are relative to
the catalogue file. In production Caddy serves them. For `dev` and `preview`, a
small middleware (`vite-data-plugin.ts`) serves `/quiz/data/*` from
`$QUIZ_DATA_DIR`. The default is `../tools/car-catalogue/data/export`, the
car-catalogue pipeline's export. It refuses paths that leave that directory.

```
QUIZ_DATA_DIR=/path/to/export npm run dev
```

The catalogue is fetched with `cache: no-cache`, so it is revalidated on every
start; the content-addressed image files can be cached forever. If the
catalogue answers 401, or an image fails and a check of the catalogue answers
401, the app goes to `/quiz/login`.

### Fields used

- **`classes[]`:**
  - `id`, `make`, `model`, `generation`. The label is make + model +
    generation, e.g. "Volkswagen Golf VII".
  - `years`: subtitle.
  - `aliases`: gallery only.
- **`colours`:** code → German name, in the order shown in the colour step.
- **`views`:** the order of the view groups in the gallery.
- **`images[]`:**
  - `id`, `class_id`, `view`, `colour`.
  - `width`, `height`: aspect ratio.
  - `files.<avif|webp>.<width>`: `<picture>` sources with srcset.
  - `credit.{author, license, license_url, source_url, modifications}`.
  - Optional: `car_box` and `details` (see Detail-Zoom).

Images with an unknown `class_id` or without files are ignored.

## Modes

- **Ganzes Bild:** the whole photo, untimed, multiple choice.
- **Kurz gezeigt:** the photo is shown for 1/2/3 s or a custom 0.5–10 s
  (default 2 s).
  - The first question starts with "Bereit?", later ones with a short 3-2-1
    countdown.
  - Timing only starts once the image has loaded and `img.decode()` has
    resolved. The photo is then visible for exactly that long and hidden
    behind a mask, and only then do the options appear.
  - Optional "Farbe auch abfragen" adds a second step with the colour codes;
    the colour is scored separately.
- **Detail-Zoom:** starts zoomed in on a detail, with four stages: detail, two
  in-between, full photo.
  - Each wrong answer is marked, disabled and zooms out one stage.
  - Right at stage 0/1/2/3 scores 4/3/2/1 points.
  - Wrong at the full photo, or when only the right answer is left, reveals
    the answer with 0 points.
  - It uses the largest rendition (normally 1280 px).
- **Modelle ansehen:** per model a header (years, aliases) and thumbnails
  grouped by view. Tap a thumbnail for a larger photo with its credit.

### All quiz modes

- **Options:** the right class plus up to 3 distractors, shuffled.
  Distractors of the same make are weighted higher (same make and model ×4,
  same make ×3, other ×1), not exclusive.
- **Question selection:** balanced across classes.
  - Classes are drawn from a shuffled bag, every class once per cycle, then
    an unused image of that class.
  - No image repeats within a round.
  - "Alle" asks every image once, with each class spread evenly over the
    round.
- **Feedback:** after each answer, with the model, years, colour and photo
  credit. The licences require attribution with the photo or on
  `data/credits.html`; both are done.
- **Keyboard:** 1–9 pick options; Enter or Space presses "Weiter" / "Bereit?".
- **Saved in localStorage:**
  - Settings: `autoquiz.settings.v1`.
  - Lifetime statistics per class and for the colour step:
    `autoquiz.stats.v1`. Updated once per round, also when a round is ended
    early with "Beenden".

## How Detail-Zoom uses `car_box` and `details`

Both are optional per image, in normalised 0–1 coordinates of the exported
image, `[x1, y1, x2, y2]`:

```
"car_box": [x1, y1, x2, y2],
"details": [{"kind": "headlight" | "taillight" | "wheel" | "grille",
             "box": [x1, y1, x2, y2], "score": 0.9, "source": "detector" | "heuristic"}]
```

1. **Pick a detail.** If `details` is present (best first), one of the first
   two entries is picked at random for variety.
2. **Fallback without `details`.** A view-based guess inside `car_box`, or
   inside the whole image if there is no `car_box`:
   - `front`: one headlight (left or right).
   - `front34`: the near headlight, assuming the car faces right as in most
     photos.
   - `rear`: a taillight.
   - `rear34`: a taillight (either side).
   - `side`: the front wheel.
   - Other views: the centre.
3. **Compute the zoom** (`src/lib/zoom.ts`):
   - Pad the box by 35 % per side.
   - Expand it to the image's aspect ratio. In normalised coordinates that
     means equal width and height.
   - Enforce a minimum size of 0.25 and clamp it inside the image.
   - Interpolate to the full image with t = 0, 0.4, 0.72, 1.
4. **Render.** A frame with the photo's aspect ratio and `overflow: hidden`.
   The `<img>` gets `transform: scale(1/w) translate(-x1·100 %, -y1·100 %)`
   (`transform-origin: 0 0`) with a 600 ms transition.

Invalid boxes are dropped and values are clamped to 0–1 when the catalogue
is loaded.

## Layout

```
index.html               Vite entry (no inline scripts), noindex
vite.config.ts           base /quiz/, ports 5180/4180, vitest config
vite-data-plugin.ts      /quiz/data/* middleware for dev and preview
playwright.config.ts     e2e projects (phone, desktop)
e2e/quiz.spec.ts         end-to-end tests
public/favicon.svg
src/
  main.tsx, App.tsx      screen state machine: start, quiz, summary, gallery
  api.ts, config.ts      catalogue loading, 401 handling, URLs
  hooks.ts               keyboard shortcuts, scroll to top
  styles.css             theme (CSS variables, dark mode), mobile first
  types.ts               catalogue types
  lib/                   pure logic with unit tests: options, selection,
                         zoom maths and fallback, stats, settings, round
  components/            Picture, PhotoFrame, OptionList, ColourPicker,
                         Feedback, Credit, Icons
  screens/               StartScreen, QuizScreen (+ quiz/Full|Flash|Zoom),
                         SummaryScreen, GalleryScreen, StatusScreens
```
