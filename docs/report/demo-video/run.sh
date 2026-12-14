#!/bin/bash
# Usage: ./run.sh part1|part1b|part2
# Runs record.mjs in the Playwright container as the current user. The videos go to videos/<part>/.
# Passwords come from the environment only (see README.md); never write them into a file in the repo.
set -euo pipefail
cd "$(dirname "$0")/.."   # docs/report, so the recorder can read ../figures
docker run --rm --user "$(id -u):$(id -g)" -e HOME=/w/demo-video/.home -v "$PWD":/w -w /w/demo-video \
  -e SKIP_ADMIN -e USER_EMAIL -e USER_PASSWORD -e ADMIN_EMAIL -e ADMIN_PASSWORD -e NEW_ITEM_TITLE \
  mcr.microsoft.com/playwright:v1.48.2-jammy \
  bash -c '[ -d node_modules/playwright ] || npm i -s --no-save playwright@1.48.2 >/dev/null 2>&1; node record.mjs '"$1"
