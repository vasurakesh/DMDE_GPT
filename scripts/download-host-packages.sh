#!/usr/bin/env bash
# Download Docker for an Ubuntu 24.04 server that has no internet. Run on a connected machine.
#   scripts/download-host-packages.sh [OUTPUT_DIRECTORY]
set -euo pipefail
output=$(realpath -m "${1:-bundle/host-packages}")
mkdir -p "$output"
docker run --rm --network "${BUILD_NETWORK:-bridge}" --env http_proxy --env https_proxy \
  --volume "$output:/out" ubuntu:24.04 sh -euc '
    apt-get update -q
    apt-get install -y -q --download-only docker.io docker-compose-v2 openssl
    cp /var/cache/apt/archives/*.deb /out/
    chmod a+r /out/*.deb'
echo "Copy $output to the server and run: sudo apt-get install ./host-packages/*.deb"
