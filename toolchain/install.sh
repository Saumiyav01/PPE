#!/usr/bin/env bash
# Installs the pinned patched toolchain; refuses on hash mismatch.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
root="$(cd "$here/.." && pwd)"
# Keep both rustup's toolchain registry and Cargo downloads inside this checkout.
export CARGO_HOME="$root/.tools/cargo"
export RUSTUP_HOME="$root/.tools/rustup"
export PATH="$CARGO_HOME/bin:$PATH"
rustup_bin="$CARGO_HOME/bin/rustup"
if [ ! -x "$rustup_bin" ]; then
    echo "local rustup not found at $rustup_bin" >&2
    echo "run toolchain/bootstrap-rustup.sh; global rustup is intentionally ignored" >&2
    exit 1
fi
url=$(grep '^url=' "$here/hopter-rustc.lock" | cut -d= -f2-)
want=$(grep '^sha256=' "$here/hopter-rustc.lock" | cut -d= -f2-)
mkdir -p "$here/dl" "$here/root"
[ -f "$here/dl/rust.tar.xz" ] || curl -sL -o "$here/dl/rust.tar.xz" "$url"
got=$(sha256sum "$here/dl/rust.tar.xz" | cut -d' ' -f1)
[ "$got" = "$want" ] || { echo "sha256 mismatch: $got != $want" >&2; exit 1; }
[ -d "$here/root/segstk-rust" ] || tar -xf "$here/dl/rust.tar.xz" -C "$here/root"
"$rustup_bin" toolchain link segstk-rust "$here/root/segstk-rust"
