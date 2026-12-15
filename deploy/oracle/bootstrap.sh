#!/usr/bin/env bash
set -Eeuo pipefail

if [[ "${EUID}" -ne 0 ]]; then
  printf 'Run as root: sudo bash %s\n' "$0" >&2
  exit 1
fi

if [[ ! -r /etc/os-release ]]; then
  echo "Cannot identify the operating system." >&2
  exit 1
fi
. /etc/os-release
if [[ "${ID:-}" != "ubuntu" || "${VERSION_ID:-}" != "24.04" ]]; then
  echo "TSM Oracle bootstrap supports Ubuntu 24.04 LTS only." >&2
  exit 1
fi

DEPLOY_USER="${TSM_DEPLOY_USER:-${SUDO_USER:-ubuntu}}"
if ! id "$DEPLOY_USER" >/dev/null 2>&1; then
  echo "Deployment user '$DEPLOY_USER' does not exist; provision the VM with an SSH user first." >&2
  exit 1
fi

export DEBIAN_FRONTEND=noninteractive
apt-get update
apt-get install -y ca-certificates curl gnupg age ufw fail2ban unattended-upgrades

install -m 0755 -d /etc/apt/keyrings
curl --fail --silent --show-error --location https://download.docker.com/linux/ubuntu/gpg \
  | gpg --dearmor --yes -o /etc/apt/keyrings/docker.gpg
chmod 0644 /etc/apt/keyrings/docker.gpg
ARCH="$(dpkg --print-architecture)"
printf 'deb [arch=%s signed-by=/etc/apt/keyrings/docker.gpg] https://download.docker.com/linux/ubuntu %s stable\n' \
  "$ARCH" "$VERSION_CODENAME" > /etc/apt/sources.list.d/docker.list
apt-get update
apt-get install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin

systemctl enable --now docker
usermod -aG docker "$DEPLOY_USER"

install -d -m 0750 /opt/tsm/releases
install -d -m 0700 /etc/tsm
install -d -m 0750 -o 100 -g 100 /srv/tsm/evidence
install -d -m 0750 /srv/tsm/backups

cat > /etc/ssh/sshd_config.d/99-tsm-hardening.conf <<'SSH'
PasswordAuthentication no
PermitRootLogin no
PubkeyAuthentication yes
SSH
sshd -t
systemctl reload ssh

ufw default deny incoming
ufw default allow outgoing
ufw allow 22/tcp
ufw allow 80/tcp
ufw allow 443/tcp
ufw allow 443/udp
ufw --force enable
systemctl enable --now fail2ban
systemctl enable --now unattended-upgrades

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)"
install -m 0644 "$SCRIPT_DIR/systemd/tsm-backup.service" /etc/systemd/system/tsm-backup.service
install -m 0644 "$SCRIPT_DIR/systemd/tsm-backup.timer" /etc/systemd/system/tsm-backup.timer
systemctl daemon-reload
systemctl enable --now tsm-backup.timer

docker version
docker compose version
age --version
printf '\nBootstrap complete. Log out and back in before using Docker as %s.\n' "$DEPLOY_USER"
printf 'Create /etc/tsm/production.env and /etc/tsm/backup.env using deploy/oracle/README.md.\n'
