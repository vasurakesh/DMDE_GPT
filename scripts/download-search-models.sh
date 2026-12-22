#!/usr/bin/env bash
# Download the two recommended models for document search. Run on a connected machine.
#   scripts/download-search-models.sh [OUTPUT_DIRECTORY]
set -euo pipefail
output=$(realpath -m "${1:-bundle/models}")
mkdir -p "$output"
fetch() {
  local name=$1 hash=$2 url=$3
  [ -f "$output/$name" ] || curl --fail --location --progress-bar --output "$output/$name" "$url"
  echo "$hash  $output/$name" | sha256sum --check
}
fetch Qwen3-Embedding-0.6B-Q8_0.gguf 06507c7b42688469c4e7298b0a1e16deff06caf291cf0a5b278c308249c3e439 \
  https://huggingface.co/Qwen/Qwen3-Embedding-0.6B-GGUF/resolve/370f27d7550e0def9b39c1f16d3fbaa13aa67728/Qwen3-Embedding-0.6B-Q8_0.gguf
fetch qwen3-reranker-0.6b-q8_0.gguf 22c9979ce4fbcdc5acdc310c6641c32797eff1aa980b8f7a2db8a8ea23429a48 \
  https://huggingface.co/ggml-org/Qwen3-Reranker-0.6B-Q8_0-GGUF/resolve/a02f48bb4f057028298c21fa033da2b30d7742d5/qwen3-reranker-0.6b-q8_0.gguf
echo "Copy both files to the models directory on the server. The installation manual says how to go on."
