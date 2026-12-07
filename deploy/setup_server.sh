#!/usr/bin/env bash
# One-time setup for the Recommendation & Cloud project server
# (AWS EC2, Ubuntu 24.04 LTS). See docs/server.md for the full story.
#
# What it does:
#   1. Updates the system packages.
#   2. Adds a 2 GB swap file.
#   3. Installs Docker Engine + the Docker Compose plugin from Docker's official repo.
#   4. Lets the current user run docker without sudo.
#   5. Runs `hello-world` and starts a small test web page on port 80.
#
# Usage, from your laptop in the repo folder:
#   scp deploy/setup_server.sh rec-cloud:~
#   ssh rec-cloud 'bash setup_server.sh'
#
# Safe to run more than once (each step checks before it changes anything).
set -euo pipefail   # stop on the first error, on unset variables, and on failures inside pipes

log() { printf '\n==> %s\n' "$*"; }

if [[ "$(. /etc/os-release && echo "$ID")" != "ubuntu" ]]; then
  echo "This script is for Ubuntu only." >&2
  exit 1
fi

# 1. Security fixes first: a fresh cloud image is often weeks behind on updates.
log "Updating packages"
sudo apt-get update -y
sudo DEBIAN_FRONTEND=noninteractive apt-get upgrade -y
sudo apt-get install -y ca-certificates curl git htop

# 2. Swap = disk space the kernel uses as overflow RAM. If training or loading the
#    recommender model briefly needs more than 8 GB, the process slows down instead
#    of being killed by the out-of-memory killer.
log "Adding 2 GB swap (skipped if it already exists)"
if ! sudo swapon --show | grep -q '/swapfile'; then
  sudo fallocate -l 2G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab   # keep it after reboot
fi

# 3. Docker from Docker's own apt repository (not Ubuntu's older docker.io package),
#    so we get the current Engine and the `docker compose` v2 plugin.
#    The GPG key lets apt verify that packages really come from Docker.
log "Installing Docker Engine and Docker Compose plugin"
if ! command -v docker >/dev/null 2>&1; then
  sudo install -m 0755 -d /etc/apt/keyrings
  sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
  sudo chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/ubuntu $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}") stable" \
    | sudo tee /etc/apt/sources.list.d/docker.list >/dev/null
  sudo apt-get update -y
  sudo apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
sudo systemctl enable --now docker   # start now and on every boot

# 4. Members of the `docker` group can talk to the Docker daemon without sudo.
log "Letting user '$USER' run docker without sudo"
sudo usermod -aG docker "$USER"

# 5. Proof that it works: hello-world, then a real web server reachable from outside.
log "Checking Docker works"
sudo docker run --rm hello-world
sudo docker compose version

log "Starting a test web page on port 80"
sudo mkdir -p /opt/rec-cloud-test
echo "<h1>Recommendation &amp; Cloud project server is up</h1><p>Served by Docker (nginx) on $(hostname) at $(date -u '+%Y-%m-%d %H:%M UTC').</p>" \
  | sudo tee /opt/rec-cloud-test/index.html >/dev/null
sudo docker rm -f rec-cloud-test >/dev/null 2>&1 || true
# -p 80:80   : server port 80 -> container port 80
# -v ...:ro  : serve our index.html, read-only
# --restart  : come back automatically after a reboot or crash
sudo docker run -d --name rec-cloud-test --restart unless-stopped -p 80:80 \
  -v /opt/rec-cloud-test:/usr/share/nginx/html:ro nginx:alpine

PUBLIC_IP="$(curl -fsS --max-time 3 https://checkip.amazonaws.com || echo '<server-ip>')"
log "Done."
echo "Open http://${PUBLIC_IP} from your phone or laptop - you should see 'Recommendation & Cloud project server is up'."
echo "Log out and back in once so 'docker' works without sudo."
echo "When the real app is ready, stop the test page with: docker rm -f rec-cloud-test"
