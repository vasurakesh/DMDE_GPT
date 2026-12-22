# shellcheck shell=bash
# Shared by the scripts in this directory. Sourced, not run.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")"
umask 077

say() { printf '\n==> %s\n' "$*"; }
fail() { printf 'Error: %s\n' "$*" >&2; exit 1; }

# The compose files in use are listed in .env as COMPOSE_FILE, which Docker Compose reads itself.
compose() { docker compose "$@"; }
manage() { compose exec -T web python manage.py "$@"; }

set_env() {
  local name=$1 value=$2
  if grep -q "^$name=" .env; then
    sed -i "s|^$name=.*|$name=$value|" .env
  else
    printf '%s=%s\n' "$name" "$value" >>.env
  fi
}
get_env() { sed -n "s/^$1=//p" .env | tail -1; }
