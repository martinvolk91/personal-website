#!/usr/bin/env bash
# Pull-based deploy, run every 2 minutes by site-deploy.timer on the server.
#
# If origin/main has moved, update this checkout, rebuild and restart the
# stack, and check it is healthy. If the new version fails, roll back to the
# previous commit. .env and the model artifacts are gitignored, so
# `git reset --hard` leaves them alone.
#
# Usage: deploy/deploy.sh [--force]   (--force redeploys even if nothing changed)
#
# A commit that failed is remembered and not retried, so a broken push isn't
# rebuilt every 2 minutes; the next push (or --force) tries again.
#
# Everything runs inside main(), which bash parses completely before running
# it, so a deploy that updates this very file can't break the run in progress.

set -euo pipefail

BRANCH=main
LOCK_FILE=/tmp/site-deploy.lock
FAILED_FILE="${XDG_STATE_HOME:-$HOME/.local/state}/site-deploy/failed-commit"

main() {
    cd "$(dirname "$(readlink -f "$0")")/.."

    exec 9>"$LOCK_FILE"
    if ! flock -n 9; then
        echo "Another deploy is running; skipping."
        return 0
    fi

    git fetch --quiet origin "$BRANCH"
    local current target
    current=$(git rev-parse HEAD)
    target=$(git rev-parse "origin/$BRANCH")

    if [ "${1:-}" != "--force" ]; then
        if [ "$current" = "$target" ]; then
            return 0
        fi
        if [ "$(cat "$FAILED_FILE" 2>/dev/null)" = "$target" ]; then
            return 0 # already failed once; wait for a new commit
        fi
    fi

    echo "Deploying $(git log -1 --format='%h %s' "$target") (was ${current:0:7})"
    git reset --hard --quiet "$target"

    if start_stack && healthy; then
        echo "Deployed ${target:0:7}"
        rm -f "$FAILED_FILE"
        docker image prune --force >/dev/null || true
        docker builder prune --force --filter until=168h >/dev/null || true
        return 0
    fi

    echo "Deploy of ${target:0:7} failed; rolling back to ${current:0:7}" >&2
    mkdir -p "$(dirname "$FAILED_FILE")"
    echo "$target" > "$FAILED_FILE"
    git reset --hard --quiet "$current"
    if start_stack && healthy; then
        echo "Rolled back to ${current:0:7}; the site is running the previous version" >&2
    else
        echo "ROLLBACK FAILED: the site may be down" >&2
    fi
    return 1
}

start_stack() {
    docker compose up --detach --build --remove-orphans
}

# Healthy = every compose service is running and the recommender and the quiz
# login answer their health checks, within about a minute. quiz-auth is only
# checked if the checked-out commit has it, so a rollback to an older commit
# still passes.
healthy() {
    local services expected _
    services=$(docker compose config --services)
    expected=$(wc -l <<<"$services")
    for _ in $(seq 1 30); do
        if [ "$(docker compose ps --status running --quiet | wc -l)" -eq "$expected" ] &&
            answers movie-recommender /api/movies/health &&
            { ! grep -qx quiz-auth <<<"$services" || answers quiz-auth /healthz; }; then
            return 0
        fi
        sleep 2
    done
    echo "Health check failed. Service states:" >&2
    docker compose ps --all >&2 || true
    return 1
}

# answers SERVICE PATH: the service's own port 8000 answers GET PATH with 2xx.
answers() {
    docker compose exec -T "$1" python -c \
        "import urllib.request; urllib.request.urlopen('http://localhost:8000$2', timeout=3)" \
        >/dev/null 2>&1
}

main "$@"; exit
