#!/usr/bin/env bash
# Install a GGUF model file and register it in DMDEGPT.
#   ./import-model.sh models/file.gguf NAME [register_model options, such as --context 32768]
# Chat models go to Ollama. With --role embedding or --role reranking, the model goes to the
# server for document search.
. "$(dirname "$0")/lib.sh"
[ $# -ge 2 ] || fail "Usage: ./import-model.sh models/file.gguf NAME [options]"
file=$(basename "$1") name=$2
shift 2
[ -f "models/$file" ] || fail "Copy the file into $(pwd)/models first."
chmod 644 "models/$file"

role=chat
for ((i = 1; i < $#; i++)); do
  if [ "${!i}" = --role ]; then next=$((i + 1)) role=${!next}; fi
done

if [ "$role" = chat ]; then
  say "Loading $file into Ollama as $name"
  compose exec -T -e FILE="/import/$file" -e NAME="$name" ollama sh -c '
    echo "FROM $FILE" >/tmp/Modelfile
    ollama create "$NAME" -f /tmp/Modelfile >/tmp/create.log 2>&1 || { cat /tmp/create.log; exit 1; }'
  parallel=$(get_env OLLAMA_NUM_PARALLEL)
  say "Registering $name"
  manage register_model "$name" --parallel "${parallel:-2}" "$@"
  exit
fi

case $role in
  embedding) options="embedding = true" ;;
  reranking) options="reranking = true" ;;
  *) fail "The role is chat, embedding or reranking." ;;
esac
[[ $name =~ ^[A-Za-z0-9._-]+$ ]] || fail "Use only letters, numbers, dots and dashes in the name."
say "Adding $name to the server for document search"
preset=models/search-models.ini
[ -f "$preset" ] || printf 'version = 1\n' >"$preset"
# A model that is installed again replaces its old section.
awk -v name="[$name]" '/^\[/ { skip = ($0 == name) } !skip' "$preset" >"$preset.new"
# A passage has to fit into one batch.
cat >>"$preset.new" <<INI

[$name]
model = /models/$file
$options
ctx-size = 8192
batch-size = 4096
ubatch-size = 4096
parallel = 2
INI
mv "$preset.new" "$preset"
chmod 644 "$preset"
compose restart inference
compose up --detach --wait inference

say "Registering $name"
manage register_model "$name" --provider "Document search" --kind llamacpp --url http://inference:8080 \
  --context 4096 --parallel 2 "$@"
