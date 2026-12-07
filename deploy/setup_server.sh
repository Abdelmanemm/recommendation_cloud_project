#!/usr/bin/env bash
# One-time setup for the Nabd Ubuntu server (AWS EC2, Ubuntu 24.04 LTS).
#
# What it does:
#   1. Updates the system packages.
#   2. Adds a 2 GB swap file (gives the box breathing room when models load).
#   3. Installs Docker Engine + the Docker Compose plugin from Docker's official repo.
#   4. Lets the current user run docker without sudo.
#   5. Runs `hello-world` and starts a small test web page on port 80.
#
# Usage (on the server):
#   curl -fsSL https://raw.githubusercontent.com/Abdelmanemm/recommendation_cloud_project/main/deploy/setup_server.sh -o setup_server.sh
#   bash setup_server.sh
#
# Safe to run more than once.
set -euo pipefail

log() { printf '\n==> %s\n' "$*"; }

if [[ "$(. /etc/os-release && echo "$ID")" != "ubuntu" ]]; then
  echo "This script is for Ubuntu only." >&2
  exit 1
fi

log "Updating packages"
sudo apt-get update -y
sudo DEBIAN_FRONTEND=noninteractive apt-get upgrade -y
sudo apt-get install -y ca-certificates curl git htop

log "Adding 2 GB swap (skipped if it already exists)"
if ! sudo swapon --show | grep -q '/swapfile'; then
  sudo fallocate -l 2G /swapfile
  sudo chmod 600 /swapfile
  sudo mkswap /swapfile
  sudo swapon /swapfile
  grep -q '^/swapfile ' /etc/fstab || echo '/swapfile none swap sw 0 0' | sudo tee -a /etc/fstab
fi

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
sudo systemctl enable --now docker

log "Letting user '$USER' run docker without sudo"
sudo usermod -aG docker "$USER"

log "Checking Docker works"
sudo docker run --rm hello-world
sudo docker compose version

log "Starting a test web page on port 80"
sudo mkdir -p /opt/nabd-test
echo "<h1>Nabd server is up</h1><p>Served by Docker on $(hostname) at $(date -u '+%Y-%m-%d %H:%M UTC').</p>" \
  | sudo tee /opt/nabd-test/index.html >/dev/null
sudo docker rm -f nabd-test >/dev/null 2>&1 || true
sudo docker run -d --name nabd-test --restart unless-stopped -p 80:80 \
  -v /opt/nabd-test:/usr/share/nginx/html:ro nginx:alpine

PUBLIC_IP="$(curl -fsS --max-time 3 https://checkip.amazonaws.com || echo '<server-ip>')"
log "Done."
echo "Open http://${PUBLIC_IP} from your phone or laptop - you should see 'Nabd server is up'."
echo "Log out and back in once so 'docker' works without sudo."
echo "When the real app is ready, stop the test page with: docker rm -f nabd-test"
