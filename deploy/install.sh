#!/usr/bin/env bash
# Install DMDEGPT on this server, or upgrade it. Needs no internet connection.
#   sudo ./install.sh --hostname dmdegpt.example.lan [--admin NAME] [--remote-ollama ADDRESS] [--sandbox ADDRESS]
. "$(dirname "$0")/lib.sh"

hostname="" admin="" remote="" sandbox=""
while [ $# -gt 0 ]; do
  case $1 in
    --hostname) hostname=${2:?}; shift 2 ;;
    --admin) admin=${2:?}; shift 2 ;;
    --remote-ollama) remote=${2:?}; shift 2 ;;
    --sandbox) sandbox=${2:?}; shift 2 ;;
    *) fail "Unknown option $1. Usage: ./install.sh --hostname NAME [--admin NAME] [--remote-ollama ADDRESS] [--sandbox ADDRESS]" ;;
  esac
done
remote=${remote#http://}
remote=${remote%/}
case $remote in
  "" | *:*) ;;
  *) remote=$remote:11434 ;;
esac
[[ $remote =~ ^([A-Za-z0-9.-]+:[0-9]+)?$ ]] || fail "Give the address as 192.168.1.50 or 192.168.1.50:11434."
case $sandbox in
  "" | *:*) ;;
  *) sandbox=$sandbox:8443 ;;
esac
[[ $sandbox =~ ^([A-Za-z0-9.-]+:[0-9]+)?$ ]] || fail "Give the address of the sandbox as 192.168.1.60 or 192.168.1.60:8443."

say "Checking this server"
docker compose version >/dev/null 2>&1 || fail "Install Docker Engine with the Compose plugin first."
command -v openssl >/dev/null || fail "Install openssl first."

# The database keeps the passwords that it was made with. New ones would lock DMDEGPT out of it.
if [ ! -f secrets/db_owner_password ] && docker volume inspect dmdegpt_postgres >/dev/null 2>&1; then
  # Every version makes the web container again, so it names the directory that was used last.
  old=$(docker ps --all --filter label=com.docker.compose.project=dmdegpt \
    --filter label=com.docker.compose.service=web \
    --format '{{.Label "com.docker.compose.project.working_dir"}}' | grep -vxF "$PWD" | head -1 || true)
  old=${old:-/path/to/the/old/directory}
  fail "This server already has a DMDEGPT database, but its passwords are not in $PWD.
Nothing was changed. To upgrade, make a backup, copy the settings of the old installation, and start again:

  sudo $old/backup.sh
  sudo cp -a $old/.env $old/secrets $old/certs $old/models $PWD/
  sudo $PWD/install.sh

The section Upgrading in docs/administration.md says more."
fi

if [ -n "$sandbox" ]; then
  for name in sandbox_token sandbox_certificate; do
    [ -f "secrets/$name" ] || fail "secrets/$name is missing. The installer on the sandbox machine made it in its directory \"access\"."
  done
fi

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

add_compose_file() {
  local files
  files=$(get_env COMPOSE_FILE)
  case $files in
    *"$1"*) ;;
    *) set_env COMPOSE_FILE "$files:$1" ;;
  esac
}
if [ -n "$remote" ]; then
  set_env REMOTE_OLLAMA "$remote"
  add_compose_file compose.remote-ollama.yaml
fi
if [ -n "$sandbox" ]; then
  set_env REMOTE_SANDBOX "$sandbox"
  add_compose_file compose.sandbox.yaml
  chmod 444 secrets/sandbox_token secrets/sandbox_certificate
fi

# The directory is closed to other users. The files are readable, because the containers run
# as unprivileged users of their own.
mkdir -p secrets certs models backups
chmod 755 certs models
for name in secret_key db_owner_password db_app_password valkey_password gateway_token qdrant_key; do
  if [ ! -f "secrets/$name" ]; then
    openssl rand -hex 32 >"secrets/$name"
    chmod 444 "secrets/$name"
  fi
done

if [ ! -f certs/server.crt ]; then
  ./make-certificate.sh "$(get_env DMDEGPT_HOSTNAME)"
fi
# nginx runs as user 101. A key that was copied here may belong to someone else.
chown 101 certs/server.key 2>/dev/null || chmod 444 certs/server.key

say "Starting the services"
# Docker Compose leaves a service alone when only the directory is new. It would go on using the
# secrets in the directory of the old version, and fail once somebody deletes that.
stale=()
for service in $(compose config --services | grep -xE "postgres|valkey|qdrant|ollama"); do
  from=$(docker ps --all --filter label=com.docker.compose.project=dmdegpt --filter "label=com.docker.compose.service=$service" \
    --format '{{.Label "com.docker.compose.project.working_dir"}}' | head -1)
  if [ -n "$from" ] && [ "$from" != "$PWD" ]; then stale+=("$service"); fi
done
if [ ${#stale[@]} -gt 0 ]; then
  compose up --detach --wait --wait-timeout 300 --no-deps --force-recreate "${stale[@]}"
fi
compose up --detach --wait --wait-timeout 300 --remove-orphans

if [ -n "$remote" ]; then
  say "Connecting to the Ollama server at $remote"
  manage register_provider "Remote Ollama" http://remote-ollama:11434
  compose exec -T model-gateway python -c "import urllib.request as u; u.urlopen('http://remote-ollama:11434/api/tags', timeout=10)" 2>/dev/null ||
    echo "Warning: $remote does not answer. Check its address, its firewall, and OLLAMA_HOST=0.0.0.0 there."
fi

if [ -n "$sandbox" ]; then
  say "Connecting to the sandbox at $sandbox"
  manage check_sandbox || echo "Warning: skills cannot run scripts until this works. Check the address and the firewall there."
fi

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
