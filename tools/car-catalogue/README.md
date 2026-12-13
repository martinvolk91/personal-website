# car-catalogue

Offline pipeline that turns Wikimedia Commons photos of common car models into
a blurred, labelled image catalogue for the private car-recognition quiz. It
runs on a workstation with an NVIDIA GPU; nothing here runs on the web server.

Stages, run in this order, all reading and writing `data/manifest.json`
through `common.py`:

| Stage | Script | Adds to each record |
|---|---|---|
| 1. Ingest | `ingest.py` | `class_id`, `source`, `raw` |
| 2. Blur plates and faces | `blur.py` | `blur` |
| 3. Label | `label.py` | `labels` |
| 4. Review | `review/` | `review` |
| 5. Export | `export.py` | writes `data/export/` |

`classes.json` lists the classes (one per make, model and generation).

## Rules

- `data/` is gitignored and must never be committed. `data/raw/` holds
  unblurred originals with readable plates and faces: never publish or upload
  anything from it. Only `data/export/` may leave this machine.
- Every published image must be human-confirmed in review (class, view,
  colour, blur), because trainees will learn any labelling mistake as fact.
- No police imagery: skip photos of police cars and other liveried emergency
  vehicles.

## Running

All commands run from this directory with `.venv/bin/python`:

```
python ingest.py [--classes a,b] [--per-class 80]   # Commons API is slow on purpose (rate limits)
python blur.py                                       # about 1-3 s per image on the GPU
python label.py                                      # about 0.4 s per image
python review/sheets.py --flagged                    # contact sheets in data/review/sheets/
python review/serve.py                               # review UI on http://127.0.0.1:8790 (press ? for keys)
python review/apply.py decisions.json                # bulk decisions from a file
python review/status.py
python export.py                                     # writes data/export/
```

Run the stages one after another, not in parallel: each saves the whole
manifest when it finishes.

### Review UI in Docker / DockMaster

The review UI also runs as a container (`review/Dockerfile`,
`docker-compose.review.yml`), with `data/` mounted and the port published on
127.0.0.1 only:

```
docker compose -f docker-compose.review.yml up -d --build   # http://localhost:8790
docker compose -f docker-compose.review.yml down
```

In DockMaster it is the configuration `car-catalogue-review` (target
`nitrogen-remote`, build always, detached): start and stop it there. From
another machine, open it through `ssh -L 8790:localhost:8790 nitrogen-remote`.
Don't run it from the venv and from Docker at the same time: both write the
manifest.

Accepting a photo records the sha256 of its blurred file (`review.blur_sha256`).
If `blur.py --force` later rewrites that file, export skips the photo until it
is reviewed again.

### Models (all run locally; images never leave this machine)

| Stage | Model | Licence |
|---|---|---|
| blur | open-image-models YOLOv9 plate detector | code MIT, weights unspecified |
| blur, label | OWLv2 `google/owlv2-base-patch16-ensemble` | Apache-2.0 |
| blur | YuNet face detector (OpenCV zoo) | MIT (trained on WIDER FACE) |
| blur | PP-OCRv3 text detector, fast-plate-ocr | Apache-2.0, MIT |
| label | Grounding DINO tiny, SAM 2.1 hiera-small, SigLIP 2 so400m | Apache-2.0 |
| label | Orient Anything v1 (DINOv2-large backbone) | CC BY 4.0 |

Model caches: `~/.cache/huggingface`, `~/.cache/open-image-models`,
`~/.cache/fast-plate-ocr`. Pipeline caches (all under the gitignored `data/`):
`data/cache/` (Commons API answers, export renditions), `data/label-cache/`
(embeddings), `data/logs/`.

### Label flags and reject reasons

- `labels.reject_reason`: `no_car`, `interior`, `detail`, `toy`, `render`,
  `police`, `multiple_cars`, `car_too_small`, `car_cut_off`, `low_resolution`
- `labels.flags`: `low_usable_conf`, `other_cars`, `car_small`, `car_cut_off`,
  `low_resolution`, `possible_{interior,detail,toy,render,police}`,
  `taxi_or_livery`, `mask_poor`, `no_car_detected`, `view_disagree`,
  `low_view_conf`, `high_viewpoint`, `colour_uncertain`, `greyscale_photo`,
  `class_outlier`
- `blur.check` is `needs_review` when plate-like text may remain, or the photo
  shows a crowd.

## Setup

```
uv venv --python 3.12 .venv
uv pip install --python .venv/bin/python torch torchvision --index-url https://download.pytorch.org/whl/cu128
uv pip install --python .venv/bin/python -r requirements.txt
```

## Manifest schema

`data/manifest.json` is one JSON object keyed by image id. Paths are relative
to `data/`. Each stage only adds or replaces its own top-level key.

```jsonc
{
  "commons-12345678": {                     // "commons-" + Commons page id
    "id": "commons-12345678",
    "class_id": "vw-golf-8",                // from classes.json
    "source": {                             // stage 1
      "provider": "wikimedia-commons",
      "title": "File:VW Golf VIII IMG_1234.jpg",
      "page_url": "https://commons.wikimedia.org/wiki/File:...",
      "image_url": "https://upload.wikimedia.org/...",   // the downloaded rendition
      "author": "Plain-text author name",
      "author_html": "<a href=...>...</a>",
      "license": "CC BY-SA 4.0",            // LicenseShortName
      "license_url": "https://creativecommons.org/licenses/by-sa/4.0",
      "category": "Category:Volkswagen Golf VIII"        // where it was found
    },
    "raw": {"path": "raw/vw-golf-8/commons-12345678.jpg", "width": 1600, "height": 1067},
    "blur": {                               // stage 2
      "path": "blurred/vw-golf-8/commons-12345678.jpg",
      "plates": [[x1, y1, x2, y2, score]],  // pixel boxes in the raw image, after enlarging
      "faces": [[x1, y1, x2, y2, score]],
      "detectors": ["..."],                 // what ran, with versions
      "check": "ok" | "needs_review",       // needs_review if the leak check found possible text left
      "check_notes": "..."
    },
    "labels": {                             // stage 3
      "usable": true,                       // an exterior photo of one whole or mostly whole car
      "usable_score": 0.97,
      "reject_reason": null,                // e.g. "interior", "detail", "multiple_cars", "toy", "police"
      "car_box": [x1, y1, x2, y2],          // main car, pixels
      "view": "front34",                    // one of common.VIEWS
      "view_conf": 0.88,
      "azimuth_deg": 35.0,                  // if the method gives one
      "colour": "GRA",                      // one of common.COLOURS
      "colour_conf": 0.7,
      "colour_alternatives": ["WEI"],
      "class_outlier": 0.12,                // 0 typical .. 1 likely not this class/generation
      "flags": ["low_view_conf"]
    },
    "review": {                             // stage 4
      "status": "accepted" | "rejected" | "pending",
      "class_id": "vw-golf-8",              // may correct stage 1
      "view": "front34",
      "colour": "GRA",
      "blur_ok": true,
      "note": ""
    }
  }
}
```
