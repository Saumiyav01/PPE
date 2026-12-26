#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."
mkdir -p .tools/openocd
cd .tools/openocd

# Ubuntu Resolute amd64 packages from the configured, signed APT repository.
packages=(openocd libhidapi-hidraw0 libjaylink0 libcapstone5 libjim0.83)
apt-get download "${packages[@]}"
for package in "${packages[@]}"; do
    archive=("${package}"_*_amd64.deb)
    if [[ ${#archive[@]} != 1 ]]; then
        echo "Expected exactly one archive for $package" >&2
        exit 1
    fi
    dpkg-deb -x "${archive[0]}" .
done
