#!/usr/bin/env bash
# Load a GGUF model file into Ollama and register it in DMDEGPT.
#   ./import-model.sh models/file.gguf NAME [register_model options, such as --context 32768]
. "$(dirname "$0")/lib.sh"
[ $# -ge 2 ] || fail "Usage: ./import-model.sh models/file.gguf NAME [options]"
file=$(basename "$1") name=$2
shift 2
[ -f "models/$file" ] || fail "Copy the file into $(pwd)/models first."
chmod 644 "models/$file"

say "Loading $file into Ollama as $name"
compose exec -T -e FILE="/import/$file" -e NAME="$name" ollama sh -c '
  echo "FROM $FILE" >/tmp/Modelfile
  ollama create "$NAME" -f /tmp/Modelfile >/tmp/create.log 2>&1 || { cat /tmp/create.log; exit 1; }'

say "Registering $name"
manage register_model "$name" --parallel "$(get_env OLLAMA_NUM_PARALLEL)" "$@"
