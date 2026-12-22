#!/usr/bin/env bash
# Install DMDEGPT on this server, or upgrade it. Needs no internet connection.
#   sudo ./install.sh --hostname dmdegpt.example.lan [--admin NAME]
. "$(dirname "$0")/lib.sh"

hostname="" admin=""
while [ $# -gt 0 ]; do
  case $1 in
    --hostname) hostname=${2:?}; shift 2 ;;
    --admin) admin=${2:?}; shift 2 ;;
    *) fail "Unknown option $1. Usage: ./install.sh --hostname NAME [--admin NAME]" ;;
  esac
done

say "Checking this server"
docker compose version >/dev/null 2>&1 || fail "Install Docker Engine with the Compose plugin first."
command -v openssl >/dev/null || fail "Install openssl first."

if [ -f SHA256SUMS ]; then
  say "Checking the files of this release"
  sha256sum --quiet --check SHA256SUMS || fail "Some files are damaged or changed. Copy the bundle again."
fi
if [ -f images.tar.gz ]; then
  say "Loading the container images"
  docker load --quiet --input images.tar.gz
fi

say "Preparing the settings"
[ -f .env ] || cp .env.example .env
[ -z "$hostname" ] || set_env DMDEGPT_HOSTNAME "$hostname"
set_env DMDEGPT_VERSION "$(cat VERSION)"
if [ -z "$(get_env COMPOSE_FILE)" ]; then
  files=compose.yaml
  if docker info --format '{{json .Runtimes}}' | grep -q nvidia; then
    files="$files:compose.gpu.yaml"
    echo "NVIDIA GPU support found."
  else
    echo "No NVIDIA container runtime found. Models will run on the processor, which is slow."
  fi
  set_env COMPOSE_FILE "$files"
fi

# The directory is closed to other users. The files are readable, because the containers run
# as unprivileged users of their own.
mkdir -p secrets certs models backups
chmod 755 certs models
for name in secret_key db_owner_password db_app_password valkey_password gateway_token; do
  if [ ! -f "secrets/$name" ]; then
    openssl rand -hex 32 >"secrets/$name"
    chmod 444 "secrets/$name"
  fi
done

if [ ! -f certs/server.crt ]; then
  ./make-certificate.sh "$(get_env DMDEGPT_HOSTNAME)"
fi

say "Starting the services"
compose up --detach --wait --wait-timeout 300 --remove-orphans

if [ -n "$admin" ]; then
  say "Creating the Super Administrator $admin"
  if [ -t 0 ]; then
    compose exec web python manage.py create_super_admin "$admin"
  else
    manage create_super_admin "$admin"
  fi
fi

port=$(get_env DMDEGPT_HTTPS_PORT)
[ "$port" = 443 ] && port="" || port=":$port"
say "DMDEGPT $(cat VERSION) is running at https://$(get_env DMDEGPT_HOSTNAME)$port"
