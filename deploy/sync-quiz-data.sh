#!/usr/bin/env bash
# Copy the quiz catalogue and photos to the server. Run it on the machine
# with the car-catalogue pipeline after every export.py.
#
# Source: tools/car-catalogue/data/export (catalogue.json, credits.html, img/),
# which holds only reviewed, blurred photos. Never point it at data/raw.
# Target: QUIZ_DATA_DIR on the server, mounted read-only into Caddy at
# /quiz-data, so a sync goes live at once without a redeploy.
#
# Photos go first and catalogue.json last, so the live catalogue never names a
# photo that isn't there yet; photos the new catalogue no longer uses are
# deleted at the end.
#
# Usage: deploy/sync-quiz-data.sh [user@host]   (default ubuntu@martinvolk.me)
# Env:   QUIZ_SYNC_KEY (SSH key, default ~/.ssh/martinvolk-lightsail),
#        QUIZ_SYNC_DEST (default /home/ubuntu/quiz-data)

set -euo pipefail

host=${1:-ubuntu@martinvolk.me}
key=${QUIZ_SYNC_KEY:-$HOME/.ssh/martinvolk-lightsail}
dest=${QUIZ_SYNC_DEST:-/home/ubuntu/quiz-data}
src="$(dirname "$(readlink -f "$0")")/../tools/car-catalogue/data/export"

if [ ! -f "$src/catalogue.json" ] || [ ! -d "$src/img" ]; then
    echo "No export in $src; run tools/car-catalogue/export.py first." >&2
    exit 1
fi

rsync_() { rsync -rtz --chmod=D755,F644 -e "ssh -i $key" "$@"; }

rsync_ --mkpath "$src/img/" "$host:$dest/img/"
rsync_ "$src/catalogue.json" "$src/credits.html" "$host:$dest/"
rsync_ --delete "$src/img/" "$host:$dest/img/"

echo "Synced $(find "$src/img" -type f | wc -l) photo files and the catalogue to $host:$dest"
