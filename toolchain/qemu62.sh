#!/bin/sh
# Run the project-local Ubuntu Jammy emulator and its compatibility libraries.
set -eu
root="$(CDPATH='' cd -- "$(dirname -- "$0")/.." && pwd)/.tools/qemu62/root"
export LD_LIBRARY_PATH="$root/lib/x86_64-linux-gnu:$root/usr/lib/x86_64-linux-gnu"
exec "$root/usr/bin/qemu-system-arm" -L "$root/usr/share/qemu" "$@"
