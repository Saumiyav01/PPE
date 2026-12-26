#!/usr/bin/env bash
# Extract the Ubuntu Jammy QEMU build using APT's signed package indexes.
set -euo pipefail
here="$(cd "$(dirname "$0")" && pwd)"
dest="$here/../.tools/qemu62"
if [[ $(dpkg --print-architecture) != amd64 ]]; then
    echo 'The local QEMU wrapper requires an amd64 Ubuntu host.' >&2
    exit 1
fi
mkdir -p "$dest/lists/partial"
cd "$dest"
apt_options=(-o "Dir::Etc::sourcelist=$here/qemu62-jammy.list"
    -o Dir::Etc::sourceparts=- -o "Dir::State::lists=$PWD/lists"
    -o Dir::Cache::pkgcache= -o Dir::Cache::srcpkgcache=)
apt-get "${apt_options[@]}" update
# Select the newest QEMU 6.2 update in the signed Jammy indexes.
version="$(apt-cache "${apt_options[@]}" madison qemu-system-arm |
    awk '$3 ~ /^1:6\.2\+/ && !found++ {print $3}')"
if [[ -z $version ]]; then
    echo 'No QEMU 6.2 package found in the Jammy indexes.' >&2
    exit 1
fi
apt-get "${apt_options[@]}" download "qemu-system-arm=$version" "qemu-system-data=$version" \
    'libaio1=0.3.112-13build1' 'libfuse3-3=3.10.5-1build1'
archive_version="${version/:/%3a}"
for package in "qemu-system-arm_${archive_version}_amd64.deb" \
    "qemu-system-data_${archive_version}_all.deb" \
    libaio1_0.3.112-13build1_amd64.deb libfuse3-3_3.10.5-1build1_amd64.deb; do
    dpkg-deb -x "$package" root
done
"$here/qemu62.sh" --version
