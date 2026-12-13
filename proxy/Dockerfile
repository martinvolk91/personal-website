# Build context: repository root (see docker-compose.yml)

# --- Stage 1: build the React frontend ---
FROM node:22 AS frontend

WORKDIR /app/frontend

COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci

COPY frontend/ ./
# The build has ESLint warnings; CRA fails on warnings when CI=true.
ENV CI=false
RUN npm run build

# --- Stage 2: build the quiz app (served at /quiz/, behind a login) ---
FROM node:22 AS quiz

WORKDIR /app/quiz

COPY quiz/package.json quiz/package-lock.json ./
RUN npm ci

COPY quiz/ ./
RUN npm run build

# --- Stage 3: serve both with Caddy and proxy /api ---
FROM caddy:2

COPY proxy/Caddyfile /etc/caddy/Caddyfile
COPY --from=frontend /app/frontend/build /srv
# Outside /srv on purpose: the site's catch-all handler serves /srv without
# a login, so the quiz files must not be reachable through it.
COPY --from=quiz /app/quiz/dist /quiz-app
