#!/usr/bin/env bash
# Build the DMDEGPT images. Needs internet access.
# BUILD_CA=file adds a certificate authority. BUILD_NETWORK=host builds on the host network.
set -euo pipefail
cd "$(dirname "$0")/.."
version=$(cat deploy/VERSION)
options=(--network "${BUILD_NETWORK:-default}")
[ -z "${BUILD_CA:-}" ] || options+=(--secret "id=build_ca,src=$BUILD_CA")
for name in http_proxy https_proxy no_proxy; do
  [ -z "${!name:-}" ] || options+=(--build-arg "$name")
done
for part in backend gateway frontend parser inference; do
  docker build --quiet "${options[@]}" --tag "dmdegpt/$part:$version" "$part"
done
docker build --quiet "${options[@]}" --target runner --tag "dmdegpt/sandbox:$version" sandbox
docker build --quiet "${options[@]}" --target executor --tag "dmdegpt/sandbox-executor:$version" sandbox
