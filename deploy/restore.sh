#!/usr/bin/env bash
# Replace the database, documents, settings and keys of this server with those in a backup.
#   ./restore.sh backups/dmdegpt-20270101-020000.tar.gz --yes
. "$(dirname "$0")/lib.sh"
file=${1:?Usage: ./restore.sh FILE --yes}
[ "${2:-}" = --yes ] || fail "This replaces everything on this server. Add --yes to go on."
[ "$(sha256sum "$file" | awk '{print $1}')" = "$(cat "$file.sha256")" ] || fail "The backup is damaged."
work=$(mktemp -d -p "$(dirname "$file")")
trap 'rm -rf "$work"' EXIT
tar -xzf "$file" -C "$work"
[ "$(cat "$work/VERSION")" = "$(cat VERSION)" ] ||
  fail "This backup is from version $(cat "$work/VERSION"). Install that version first, then upgrade."

say "Stopping the services"
compose down
[ ! -d secrets ] || mv secrets "secrets.before-restore-$(date +%s)"
cp -a "$work/secrets" secrets
cp -a "$work/certs/." certs/
cp -a "$work/.env" .env

say "Restoring the database"
# The database is made again, so that it takes on the passwords in the backup.
docker volume rm dmdegpt_postgres dmdegpt_valkey dmdegpt_qdrant dmdegpt_files >/dev/null 2>&1 || true
compose up --detach --wait postgres
compose exec -T postgres pg_restore -U dmdegpt_owner -d dmdegpt --exit-on-error <"$work/database.dump"

say "Starting the services"
compose up --detach --wait --wait-timeout 300
manage audit_verify

say "Restoring the documents and the search index"
compose exec -T web tar -xf - -C /data/files <"$work/files.tar"
manage vectors_restore /data/files/index-backup
compose exec -T web rm -rf /data/files/index-backup
say "The backup was restored. The keys from before are in secrets.before-restore-*: delete them when all is well."
