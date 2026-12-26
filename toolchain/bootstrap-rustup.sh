#!/usr/bin/env bash
# Install only rustup's manager under .tools/; the PPE compiler is installed separately.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
# shellcheck source=toolchain/env.sh
source "$here/env.sh"

host="x86_64-unknown-linux-gnu"
version="1.28.2"
sha256="20a06e644b0d9bd2fbdbfd52d42540bdde820ea7df86e92e533c073da0cdd43c"
url="https://static.rust-lang.org/rustup/archive/$version/$host/rustup-init"
download="$PPE_ROOT/.tools/downloads/rustup-init-$version-$host"
mkdir -p "$(dirname "$download")" "$CARGO_HOME" "$RUSTUP_HOME"

if [ ! -f "$download" ] || [ "$(sha256sum "$download" | cut -d' ' -f1)" != "$sha256" ]; then
    curl --fail --location --proto '=https' --tlsv1.2 --output "$download.tmp" "$url"
    printf '%s  %s\n' "$sha256" "$download.tmp" | sha256sum --check --status
    mv "$download.tmp" "$download"
fi
chmod 0755 "$download"
"$download" -y --no-modify-path --profile minimal --default-toolchain none \
    --default-host "$host"
"$CARGO_HOME/bin/rustup" --version
