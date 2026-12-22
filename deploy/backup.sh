#!/usr/bin/env bash
# Save the database, the settings and the keys. Models are not included: keep their files.
#   ./backup.sh [DIRECTORY]
. "$(dirname "$0")/lib.sh"
target=$(realpath -m "${1:-backups}")
mkdir -p "$target"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

compose exec -T postgres pg_dump -U dmdegpt_owner -d dmdegpt --format=custom >"$work/database.dump"
cp -a .env VERSION secrets certs "$work/"
file="$target/dmdegpt-$(date +%Y%m%d-%H%M%S).tar.gz"
tar -czf "$file" -C "$work" .
sha256sum "$file" | awk '{print $1}' >"$file.sha256"
echo "Saved $file"
echo "This file holds every conversation and all keys. Store it encrypted, on another machine."
