#!/usr/bin/env bash
# Make the file that carries a release to a server without internet. Run on a connected machine.
#   scripts/build-bundle.sh [--with-image vllm/vllm-openai:TAG] [OUTPUT_DIRECTORY]
set -euo pipefail
cd "$(dirname "$0")/.."
version=$(cat deploy/VERSION)
extra=()
while [ "${1:-}" = --with-image ]; do
  extra+=("$2")
  shift 2
done
output=$(realpath -m "${1:-bundle}")
name=dmdegpt-$version
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$output" "$work/$name"

scripts/build-images.sh
images=("dmdegpt/backend:$version" "dmdegpt/gateway:$version" "dmdegpt/frontend:$version"
  "dmdegpt/parser:$version" "dmdegpt/inference:$version")
# Third-party images are named once, in compose.yaml.
mapfile -t third_party < <(sed -nE 's/^ *image: ([^$]+)$/\1/p' deploy/compose.yaml)
for image in "${third_party[@]}" "${extra[@]}"; do
  docker image inspect "$image" >/dev/null 2>&1 || docker pull --quiet "$image"
  images+=("$image")
done

cp deploy/*.yaml deploy/*.sh deploy/VERSION deploy/.env.example "$work/$name/"
cp -r deploy/postgres docs "$work/$name/"
echo "Saving ${#images[@]} images"
docker save "${images[@]}" | gzip -1 >"$work/$name/images.tar.gz"
docker image inspect "${images[@]}" --format '{{index .RepoTags 0}} {{.Id}}' >"$work/$name/IMAGES"
(cd "$work/$name" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum >SHA256SUMS)
tar -cf "$output/$name.tar" -C "$work" "$name"
(cd "$output" && sha256sum "$name.tar" >"$name.tar.sha256")
ls -lh "$output/$name.tar"
