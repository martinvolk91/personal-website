# personal-website

Monorepo for martinvolk.me: the React frontend plus the backends for its
showcase apps, served from a single origin behind a Caddy reverse proxy.

## Layout

```
frontend/                      Create React App site (see frontend/README.md, frontend/License.md)
services/movie-recommender/    Flask API: POST /api/movies/recommend (implicit ALS model)
  artifacts/                   gitignored: model .pkl and movies.parquet
services/quiz-auth/            password login for the private quiz (Flask)
quiz/                          private car-recognition quiz, Vite + React (German UI)
tools/car-catalogue/           offline pipeline that builds the quiz's photo catalogue
tools/time-space-map/          exports the time-space map's data (frontend/public/data/time-space-map/) and its write-up figure's data
proxy/                         Caddyfile + Dockerfile that builds both frontends and proxies /api
deploy/                        automatic deploys (deploy.sh + systemd timer), server setup, quiz data sync
docker-compose.yml
.env.example                   template for .env (gitignored)
```

Routing (proxy/Caddyfile):

- `/api/movies/*` -> movie-recommender:8000
- `/quiz/*` -> the quiz, behind a login (see "Car quiz" below)
- everything else -> the built React app, with fallback to index.html
- any `www.` host -> permanent redirect to the bare host (path and query kept)
- responses are compressed (zstd, gzip); `/static/*` (content-hashed) is
  cached for a year, everything else is revalidated so deploys show up at once

## Run locally

1. Put the artifacts in place (see below).
2. Start everything:

   ```
   docker compose up -d --build
   ```

   The site is at http://localhost:8080. Stop with `docker compose down`.

For frontend development with hot reload, keep the compose stack running and
run `npm ci && npm start` in `frontend/`. The CRA dev server (port 3000)
forwards `/api` requests to http://localhost:8080 (the `proxy` field in
frontend/package.json).

## Production

The site runs on an AWS Lightsail instance (`martinvolk-web`: Ubuntu 24.04,
2 GB, eu-west-1) with a static IP; DNS is in Route 53. The checkout is
`/home/ubuntu/personal-website`, with this `.env`:

```
HTTP_PORT=80
HTTPS_PORT=443
SITE_ADDRESS="martinvolk.me, www.martinvolk.me"
```

Caddy obtains the HTTPS certificates itself on first start (DNS and port 80/443
must already be in place) and renews them automatically. They are stored in
the `caddy_data` volume, so restarts and rebuilds reuse them; don't delete it
(`docker compose down -v` would), or Caddy has to request new ones and may hit
Let's Encrypt rate limits. `www.martinvolk.me` redirects to `martinvolk.me`.

Plus the quiz settings (see "Car quiz"): `QUIZ_PASSWORD_HASH`, `QUIZ_SECRET`
and `QUIZ_DATA_DIR=/home/ubuntu/quiz-data`.

Health check: `GET https://martinvolk.me/api/movies/health`.

Visits: Caddy writes an access log (one JSON line per request, client IP
included, cookies redacted) to the `caddy_logs` volume. It starts a new file
daily and deletes files older than 14 days. `deploy/visits.sh` lists who
opened which pages, quiz logins and quiz photos loaded, with your own
connection marked; run it on a machine with the server's SSH key.

### Deploys

Pushing to `main` deploys automatically, usually within 2-3 minutes.
`site-deploy.timer` runs `deploy/deploy.sh` every 2 minutes. If `origin/main`
has moved, it updates the checkout, runs `docker compose up -d --build`, and
checks that every service is running and that the recommender and quiz
login health checks answer. If that fails, it rolls back to the previous
commit and skips the failed commit until the next push. The server pulls from GitHub, so GitHub
needs no access to the server.

On the server:

- deploy log: `journalctl -u site-deploy -n 50`
- check for a new commit now: `sudo systemctl start site-deploy`
- redeploy the current commit, e.g. to retry a failed one: `deploy/deploy.sh --force`

Changes to `deploy/systemd/*` only take effect after copying them to
`/etc/systemd/system/` and running `sudo systemctl daemon-reload`.

### Rebuilding the server

1. Create a Lightsail Ubuntu 24.04 instance with `deploy/server-setup.sh` as
   its launch script, after putting your SSH public key into it. Attach a
   static IP. Firewall: 80/tcp and 443/tcp+udp open to all, 22 only from your
   own IP.
2. On the server: `git clone https://github.com/martinvolk91/personal-website.git`
3. Download the artifacts (see below) into `services/movie-recommender/artifacts/`.
   From a machine with AWS access, `aws s3 presign s3://martinvolk-site-artifacts/movie-recommender/<file> --expires-in 900`
   gives a short-lived URL to `curl -o` on the server, so no AWS key is needed there.
4. Create `.env` as above, copy the quiz data over (`deploy/sync-quiz-data.sh`,
   see "Car quiz") and run `docker compose up -d --build`.
5. Install the deploy timer:

   ```
   sudo cp deploy/systemd/site-deploy.* /etc/systemd/system/
   sudo systemctl daemon-reload
   sudo systemctl enable --now site-deploy.timer
   ```

6. Point the A records for `martinvolk.me` and `www.martinvolk.me` at the new static IP.

## Model artifacts

`services/movie-recommender/artifacts/` must contain:

- `movielens_implicit_cpu_v02.pkl`: the trained implicit ALS model
- `movies.parquet`: movie_id -> title lookup

They are not committed or baked into the image; compose mounts the directory
read-only at `/app/artifacts`. The service reads `MODEL_PATH` and
`MOVIES_PATH` if set. The originals are kept in the private, versioned S3
bucket `martinvolk-site-artifacts` under `movie-recommender/`.

The pickle only loads with the pinned library versions in
services/movie-recommender/requirements.txt (implicit 0.7.1, numpy 1.25,
scipy 1.11), which is why the image uses Python 3.11.

## Car quiz

A private training quiz at https://martinvolk.me/quiz/ for one person
learning to recognise car models: photos shown whole, only briefly, or zoomed
in on a detail. The UI is German. It is not linked from the site and every
part of it, photos included, needs the password.

- `quiz/`: the app (Vite + React), built into the proxy image at `/quiz-app`.
  See quiz/README.md for development.
- `services/quiz-auth/`: the login page and session check. Caddy sends every
  `/quiz/*` request through `forward_auth` to it, except the login page.
  See services/quiz-auth/README.md.
- Photos and `catalogue.json` come from `tools/car-catalogue/` (blurred,
  reviewed Wikimedia Commons photos; see its README). They are not in git:
  compose mounts `QUIZ_DATA_DIR` read-only into Caddy at `/quiz-data`
  (default `tools/car-catalogue/data/export`, the pipeline's output).

Locally the quiz is at http://localhost:8080/quiz/ once `.env` has a
`QUIZ_PASSWORD_HASH` and `QUIZ_SECRET`. Make both with:

```
python3 services/quiz-auth/hash_password.py --secret
```

Without them the quiz stays locked.

Production:

- New photos: run the pipeline's `export.py`, then `deploy/sync-quiz-data.sh`
  on the pipeline machine. It copies the export to `/home/ubuntu/quiz-data`
  over SSH and is live at once, with no redeploy.
- New password: put a new `QUIZ_PASSWORD_HASH` into the server's `.env`, then
  `docker compose up -d quiz-auth`. This logs every session out.
