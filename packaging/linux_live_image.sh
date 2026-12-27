#!/bin/bash
# Use the actual Mint and Zorin userlands. Neither project supplies a base container.
set -euo pipefail
case "$1" in
  linuxmint)
    url=https://mirrors.edge.kernel.org/linuxmint/stable/22.2/linuxmint-22.2-xfce-64bit.iso
    sha=dea13e523dca28e3aa48d90167a6368c63e1b3251492115417fdbf648551558f ;;
  zorin)
    url=https://mirror.umd.edu/zorin/18/Zorin-OS-18.2-Core-64-bit.iso
    sha=af074bb908490b31a9ccb0ae728b77a0928c8b53b35d0a527e772c94b01bbeac ;;
  *) exit 2 ;;
esac
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
curl --disable --fail --silent --show-error --location --proto '=https' --proto-redir '=https' \
    --max-time 600 --retry 1 --max-filesize 4500000000 --output live.iso "$url"
printf '%s  live.iso\n' "$sha" | sha256sum --check
7z e -so live.iso casper/filesystem.squashfs > live.squashfs
rm live.iso
if ! command -v unsquashfs; then
    apt-get download squashfs-tools
    dpkg-deb -x squashfs-tools_*.deb tools
    export PATH="$PWD/tools/usr/bin:$PATH"
fi
# snapd's empty mount point on Zorin has mode 000, even for the extracting user.
unsquashfs -no-xattrs -no-progress -excludes -d root live.squashfs dev boot usr/lib/modules usr/lib/firmware var/lib/snapd/void
rm live.squashfs
tar --owner=0 --group=0 -C root -cf - . | docker import - "local/$1:live"
