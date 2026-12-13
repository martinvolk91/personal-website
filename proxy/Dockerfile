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

# --- Stage 2: serve it with Caddy and proxy /api ---
FROM caddy:2

COPY proxy/Caddyfile /etc/caddy/Caddyfile
COPY --from=frontend /app/frontend/build /srv
