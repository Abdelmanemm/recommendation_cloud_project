# Backup demo video (R3)

`record.mjs` drives the live site, https://recomart.azteac.com, in a headless
Chromium (Playwright 1.48.2, in Docker) and records it at 1440×900, with a
caption bar for each step and a visible pointer. The flow follows
[`../demo-script.md`](../demo-script.md). The video is **not in Git**: it is
kept next to the report as `RecoMart_Demo.mp4`.

## Record it

The recording changes the live site: it signs up a new account, rates 5 items
and, as admin, adds one product. Never retrain during the live demo.

```bash
cd docs/report/demo-video
export USER_EMAIL="video.$(date +%m%d%H%M)@example.com" USER_PASSWORD="$(openssl rand -base64 12)"
export NEW_ITEM_TITLE="<a new product name, starting with the brand RecoMart Roasters>"
# The admin login, read on the server into the environment (not printed, not saved):
while IFS='=' read -r k v; do case "$k" in email) export ADMIN_EMAIL="$v";; password) export ADMIN_PASSWORD="$v";; esac; done \
  < <(ssh rec-cloud cat /srv/rec-cloud/admin-credentials)

./run.sh part1     # guest, sign-up, Help Me Choose, item page, 5 ratings, admin adds the item (about 3 min)
./run.sh part1b    # the new item before a retrain: "From the same category"
ssh rec-cloud 'cd /srv/rec-cloud/app && docker compose run --rm trainer'   # about 5 min, both CPUs
./run.sh part2     # after the retrain: "Similar to this item", /api/health, the R1 chart
```

`SKIP_ADMIN=1 ./run.sh part1` stops before the admin step, for a trial run that
adds no product.

## Make the MP4

Each part leaves one `.webm` in `videos/<part>/`. Join them and convert:

```bash
for p in part1 part1b part2; do echo "file '$(ls videos/$p/*.webm)'"; done > parts.txt
ffmpeg -f concat -safe 0 -i parts.txt -c:v libx264 -crf 20 -preset slow -pix_fmt yuv420p -r 25 \
  -movflags +faststart ../../../../RecoMart_Demo.mp4
```

Watch it once from start to end before using it.
