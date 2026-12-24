#!/usr/bin/env bash
# Install the sandbox for the scripts of skills, or upgrade it. It needs a machine of its own, such
# as a small virtual machine, and no internet connection.
#   sudo ./install.sh --address 192.168.1.60
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
umask 077
say() { printf '\n==> %s\n' "$*"; }
fail() { printf 'Error: %s\n' "$*" >&2; exit 1; }

address="" trial=""
while [ $# -gt 0 ]; do
  case $1 in
    --address) address=${2:?}; shift 2 ;;
    --trial-on-same-server) trial=yes; shift ;;
    *) fail "Unknown option $1. Usage: ./install.sh --address IP_OR_NAME" ;;
  esac
done
[[ $address =~ ^[A-Za-z0-9.-]+$ ]] || fail "Give the address of this machine: ./install.sh --address 192.168.1.60"

say "Checking this machine"
docker compose version >/dev/null 2>&1 || fail "Install Docker Engine with the Compose plugin first."
command -v openssl >/dev/null || fail "Install openssl first."
if docker volume inspect dmdegpt_postgres >/dev/null 2>&1; then
  [ -n "$trial" ] || fail "DMDEGPT itself is on this machine. The sandbox needs another one, so that a
script which breaks out finds nothing there. To try it out here anyway, with test data only, add
--trial-on-same-server."
  echo "Warning: the sandbox shares this machine with DMDEGPT. Use this for a trial only."
fi

if [ -f SHA256SUMS ]; then
  say "Checking the files of this release"
  sha256sum --quiet --check SHA256SUMS || fail "Some files are damaged or changed. Copy the bundle again."
fi
if [ -f images.tar.gz ]; then
  say "Loading the container images"
  docker load --quiet --input images.tar.gz
fi

has_gvisor() { docker info --format '{{json .Runtimes}}' | grep -q '"runsc"'; }
if [ -f gvisor.tar.gz ] && ! cmp -s gvisor.version /usr/local/lib/gvisor/version; then
  say "Installing gVisor $(cat gvisor.version)"
  [ "$(id -u)" = 0 ] || fail "Installing gVisor needs root. Start this with sudo."
  # Beside the old one first, so that a running container never sees half a program.
  rm -rf /usr/local/lib/gvisor.new
  install -d -m 755 /usr/local/lib/gvisor.new
  tar -xzf gvisor.tar.gz -C /usr/local/lib/gvisor.new --no-same-owner
  install -m 644 gvisor.version /usr/local/lib/gvisor.new/version
  chmod -R a+rX /usr/local/lib/gvisor.new
  rm -rf /usr/local/lib/gvisor.old
  [ ! -d /usr/local/lib/gvisor ] || mv /usr/local/lib/gvisor /usr/local/lib/gvisor.old
  mv /usr/local/lib/gvisor.new /usr/local/lib/gvisor
  rm -rf /usr/local/lib/gvisor.old
fi
if ! has_gvisor; then
  [ -x /usr/local/lib/gvisor/runsc ] || fail "gVisor is not installed, and this directory has no gvisor.tar.gz."
  /usr/local/lib/gvisor/runsc install
  # Docker reads its runtimes again without stopping any container.
  if command -v systemctl >/dev/null && systemctl is-active --quiet docker 2>/dev/null; then
    systemctl reload docker
  else
    kill -HUP "$(cat /var/run/docker.pid)"
  fi
  for _ in $(seq 20); do has_gvisor && break; sleep 0.5; done
  has_gvisor || fail "Docker does not list the runtime runsc. See /etc/docker/daemon.json."
fi

say "Preparing the settings"
[ -f .env ] || cp .env.example .env
sed -i '/^SANDBOX_VERSION=/d' .env
echo "SANDBOX_VERSION=$(cat VERSION)" >>.env
mkdir -p secrets access
if [ ! -f secrets/key ]; then
  case $address in
    *[!0-9.]*) name="DNS:$address" ;;
    *) name="IP:$address" ;;
  esac
  openssl req -x509 -newkey ec -pkeyopt ec_paramgen_curve:P-256 -nodes -days 3650 \
    -subj "/CN=DMDEGPT sandbox" -addext "subjectAltName=$name" \
    -keyout secrets/key -out access/sandbox_certificate 2>/dev/null
  openssl rand -hex 32 >access/sandbox_token
fi
# These directories are closed to other users. The runner has no right to read past that.
chmod 444 secrets/key access/*

say "Starting the sandbox"
docker compose up --detach --wait --wait-timeout 120 --remove-orphans ||
  fail "It did not start. Look at: docker compose logs runner"

port=$(sed -n 's/^SANDBOX_PORT=//p' .env | tail -1)
say "The sandbox $(cat VERSION) is running at $address:${port:-8443}"
cat <<END
Copy both files in $PWD/access to the directory "secrets" of DMDEGPT on its server. There, start:

  sudo ./install.sh --sandbox $address:${port:-8443}

The firewall of this machine should accept connections to port ${port:-8443} from that server only.
END
