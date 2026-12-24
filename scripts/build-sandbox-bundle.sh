#!/usr/bin/env bash
# Make the file that carries the sandbox to its machine. Run on a connected machine with dpkg-deb,
# after scripts/build-images.sh.
#   scripts/build-sandbox-bundle.sh [OUTPUT_DIRECTORY]
set -euo pipefail
cd "$(dirname "$0")/.."
# Look for security fixes at https://github.com/google/gvisor/releases before each release.
gvisor=20261224.0
gvisor_sha256=41d82f93ba4b38e21a9d51991da115dec60c6bfe7399f3a64fc26b231537428f
gvisor_url=https://storage.googleapis.com/gvisor/releases/pool/$gvisor/binary-amd64/runsc.deb

version=$(cat deploy/VERSION)
output=$(realpath -m "${1:-bundle}")
name=dmdegpt-sandbox-$version
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
mkdir -p "$output" "$work/$name" "$work/gvisor"

curl --fail --silent --show-error --location --output "$work/runsc.deb" "$gvisor_url"
echo "$gvisor_sha256  $work/runsc.deb" | sha256sum --quiet --check
dpkg-deb --extract "$work/runsc.deb" "$work/gvisor"
tar -czf "$work/$name/gvisor.tar.gz" -C "$work/gvisor/usr/bin" .
echo "$gvisor" >"$work/$name/gvisor.version"

cp sandbox/deploy/compose.yaml sandbox/deploy/install.sh sandbox/deploy/.env.example deploy/VERSION "$work/$name/"
docker save "dmdegpt/sandbox:$version" "dmdegpt/sandbox-executor:$version" | gzip -1 >"$work/$name/images.tar.gz"
(cd "$work/$name" && find . -type f ! -name SHA256SUMS -print0 | sort -z | xargs -0 sha256sum >SHA256SUMS)
tar -cf "$output/$name.tar" -C "$work" "$name"
(cd "$output" && sha256sum "$name.tar" >"$name.tar.sha256")
ls -lh "$output/$name.tar"
