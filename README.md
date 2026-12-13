# personal-website

Monorepo for martinvolk.me: the React frontend plus two small Flask backends,
served from a single origin behind a Caddy reverse proxy.

## Layout

```
frontend/                      Create React App site (see frontend/README.md, frontend/License.md)
services/movie-recommender/    Flask API: POST /api/movies/recommend (implicit ALS model)
  artifacts/                   gitignored: model .pkl and movies.parquet
services/contact/              Flask API: POST /api/contact (sends mail via Gmail SMTP)
proxy/                         Caddyfile + Dockerfile that builds the frontend and proxies /api
docker-compose.yml
.env.example                   template for .env (gitignored)
```

Routing (proxy/Caddyfile):

- `/api/movies/*` -> movie-recommender:8000
- `/api/contact*` -> contact:8000
- everything else -> the built React app, with fallback to index.html

## Run locally

1. Put the artifacts in place (see below).
2. Optionally `cp .env.example .env` and fill in the mail credentials. Without
   it the stack still starts, but `/api/contact` fails to send.
3. Start everything:

   ```
   docker compose up -d --build
   ```

   The site is at http://localhost:8080. Stop with `docker compose down`.

For frontend development with hot reload, keep the compose stack running and
run `npm ci && npm start` in `frontend/`. The CRA dev server (port 3000)
forwards `/api` requests to http://localhost:8080 (the `proxy` field in
frontend/package.json).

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
