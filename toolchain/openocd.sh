#!/usr/bin/env bash
set -euo pipefail
root="$(cd "$(dirname "$0")/../.tools/openocd" && pwd)"
export LD_LIBRARY_PATH="$root/usr/lib/x86_64-linux-gnu${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
exec "$root/usr/bin/openocd" -s "$root/usr/share/openocd/scripts" "$@"
