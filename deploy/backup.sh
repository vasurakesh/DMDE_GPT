#!/usr/bin/env bash
# Save the database, the documents, the search index, the settings and the keys. Models are not
# included: keep their files.
#   ./backup.sh [DIRECTORY]
. "$(dirname "$0")/lib.sh"
target=$(realpath -m "${1:-backups}")
mkdir -p "$target"
work=$(mktemp -d -p "$target")
trap 'rm -rf "$work"' EXIT

compose exec -T postgres pg_dump -U dmdegpt_owner -d dmdegpt --format=custom >"$work/database.dump"
# After the database, so that every file it names is there. Files are never changed, only added.
manage vectors_backup /data/files/index-backup
compose exec -T web tar -cf - -C /data/files --exclude=./incoming . >"$work/files.tar"
compose exec -T web rm -rf /data/files/index-backup
cp -a .env VERSION secrets certs "$work/"
file="$target/dmdegpt-$(date +%Y%m%d-%H%M%S).tar.gz"
tar -czf "$file" -C "$work" .
sha256sum "$file" | awk '{print $1}' >"$file.sha256"
echo "Saved $file"
echo "This file holds every conversation, every document and all keys. Store it encrypted, on another machine."
