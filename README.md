# personal-website

Monorepo for martinvolk.me: the React frontend plus the backends for its
showcase apps, served from a single origin behind a Caddy reverse proxy.

## Layout

```
frontend/                      Create React App site (see frontend/README.md, frontend/License.md)
services/movie-recommender/    Flask API: POST /api/movies/recommend (implicit ALS model)
  artifacts/                   gitignored: model .pkl and movies.parquet
proxy/                         Caddyfile + Dockerfile that builds the frontend and proxies /api
docker-compose.yml
.env.example                   template for .env (gitignored)
```

Routing (proxy/Caddyfile):

- `/api/movies/*` -> movie-recommender:8000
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

On the server:

1. Point DNS at the server: A records for `martinvolk.me` and
   `www.martinvolk.me` (plus AAAA records if it has IPv6).
2. Open ports 80 (TCP) and 443 (TCP and UDP, UDP is for HTTP/3) in the
   firewall.
3. Put the artifacts in place (see below) and create `.env` with:

   ```
   HTTP_PORT=80
   HTTPS_PORT=443
   SITE_ADDRESS="martinvolk.me, www.martinvolk.me"
   ```

4. Start everything:

   ```
   docker compose up -d --build
   ```

Caddy obtains the HTTPS certificates itself on first start (DNS and port 80/443
must already be in place) and renews them automatically. They are stored in
the `caddy_data` volume, so restarts and rebuilds reuse them; don't delete it
(`docker compose down -v` would), or Caddy has to request new ones and may hit
Let's Encrypt rate limits. `www.martinvolk.me` redirects to `martinvolk.me`.

Health check: `GET https://martinvolk.me/api/movies/health`.

## Model artifacts

`services/movie-recommender/artifacts/` must contain:

- `movielens_implicit_cpu_v02.pkl`: the trained implicit ALS model
- `movies.parquet`: movie_id -> title lookup

Both currently come from the old flask-portfolio repo. They are not committed
or baked into the image; compose mounts the directory read-only at
`/app/artifacts`. The service reads `MODEL_PATH` and `MOVIES_PATH` if set.
The plan is to fetch them from S3 later.

The pickle only loads with the pinned library versions in
services/movie-recommender/requirements.txt (implicit 0.7.1, numpy 1.25,
scipy 1.11), which is why the image uses Python 3.11.
